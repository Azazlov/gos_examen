#!/usr/bin/env python3
"""
Script to rollback MySQL users, databases, and privileges created by setup_users.py.
Each step is logged.
"""

import mysql.connector
from mysql.connector import Error
import logging
import getpass
import sys
import os

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('rollback_users.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


def connect_to_mysql(host: str, user: str, password: str, port: int = 3306):
    """Connect to MySQL server."""
    try:
        connection = mysql.connector.connect(
            host=host,
            user=user,
            password=password,
            port=port
        )
        logger.info(f"Connected to MySQL server at {host}:{port}")
        return connection
    except Error as e:
        logger.error(f"Error connecting to MySQL: {e}")
        raise


def revoke_privileges(cursor, username: str, db_name: str, host: str = 'localhost'):
    """Revoke all privileges from user on database."""
    try:
        cursor.execute(f"REVOKE ALL PRIVILEGES ON `{db_name}`.* FROM '{username}'@'{host}'")
        cursor.execute("FLUSH PRIVILEGES")
        logger.info(f"Privileges revoked for '{username}'@'{host}' on database '{db_name}'")
    except Error as e:
        logger.warning(f"Error revoking privileges (may not exist): {e}")


def drop_database(cursor, db_name: str):
    """Drop a database."""
    try:
        cursor.execute(f"DROP DATABASE IF EXISTS `{db_name}`")
        logger.info(f"Database '{db_name}' dropped successfully")
    except Error as e:
        logger.error(f"Error dropping database {db_name}: {e}")
        raise


def drop_user(cursor, username: str, host: str = 'localhost'):
    """Drop a MySQL user."""
    try:
        cursor.execute(f"DROP USER IF EXISTS '{username}'@'{host}'")
        logger.info(f"User '{username}'@'{host}' dropped successfully")
    except Error as e:
        logger.error(f"Error dropping user {username}: {e}")
        raise


def rollback_user(username: str, connection, host: str = 'localhost'):
    """Complete rollback for a single user."""
    db_name = f"{username}_db"
    cursor = connection.cursor()
    
    try:
        # Step 1: Revoke privileges
        revoke_privileges(cursor, username, db_name, host)
        connection.commit()
        
        # Step 2: Drop database
        drop_database(cursor, db_name)
        connection.commit()
        
        # Step 3: Drop user
        drop_user(cursor, username, host)
        connection.commit()
        
        logger.info(f"Rollback completed for user: {username}")
        
    except Error as e:
        logger.error(f"Error rolling back user {username}: {e}")
        connection.rollback()
        raise
    finally:
        cursor.close()


def get_existing_users(connection, usernames: list, host: str = 'localhost') -> list:
    """Check which users from the list actually exist in the database."""
    cursor = connection.cursor()
    existing_users = []
    
    try:
        for username in usernames:
            db_name = f"{username}_db"
            # Check if user exists
            cursor.execute(
                "SELECT 1 FROM mysql.user WHERE user = %s AND host = %s",
                (username, host)
            )
            if cursor.fetchone():
                existing_users.append(username)
                logger.info(f"User '{username}'@'{host}' exists - will be removed")
            else:
                logger.warning(f"User '{username}'@'{host}' does not exist - skipping")
            
            # Check if database exists
            cursor.execute(
                "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s",
                (db_name,)
            )
            if cursor.fetchone():
                logger.info(f"Database '{db_name}' exists - will be dropped")
            else:
                logger.warning(f"Database '{db_name}' does not exist")
    except Error as e:
        logger.error(f"Error checking existing users: {e}")
    finally:
        cursor.close()
    
    return existing_users


def delete_encryption_key(key_file: str = 'encryption.key'):
    """Delete the encryption key file."""
    try:
        if os.path.exists(key_file):
            os.remove(key_file)
            logger.info(f"Encryption key file '{key_file}' deleted")
        else:
            logger.warning(f"Encryption key file '{key_file}' not found")
    except Exception as e:
        logger.error(f"Error deleting encryption key file: {e}")


def delete_log_files():
    """Delete log files."""
    log_files = ['setup_users.log', 'rollback_users.log']
    for log_file in log_files:
        try:
            if os.path.exists(log_file):
                os.remove(log_file)
                logger.info(f"Log file '{log_file}' deleted")
        except Exception as e:
            logger.error(f"Error deleting log file {log_file}: {e}")


def main():
    """Main function to rollback MySQL users."""
    logger.info("=" * 60)
    logger.info("Starting MySQL User Rollback Script")
    logger.info("=" * 60)
    
    # MySQL connection parameters
    mysql_host = input("Enter MySQL host (default: localhost): ") or 'localhost'
    mysql_port = int(input("Enter MySQL port (default: 3306): ") or '3306')
    mysql_root_user = input("Enter MySQL root user (default: root): ") or 'root'
    mysql_root_password = getpass.getpass("Enter MySQL root password: ")
    
    # Connect to MySQL
    try:
        connection = connect_to_mysql(mysql_host, mysql_root_user, mysql_root_password, mysql_port)
    except Error as e:
        logger.error(f"Failed to connect to MySQL: {e}")
        sys.exit(1)
    
    try:
        # Get list of users to rollback
        print("\nEnter usernames to rollback (comma-separated):")
        usernames_input = input("> ")
        usernames = [u.strip() for u in usernames_input.split(',') if u.strip()]
        
        if not usernames:
            logger.warning("No usernames provided. Exiting.")
            sys.exit(0)
        
        logger.info(f"Users to rollback: {usernames}")
        
        # Check which users actually exist
        existing_users = get_existing_users(connection, usernames, mysql_host)
        
        if not existing_users:
            logger.warning("No existing users found to rollback.")
        
        # Rollback each user
        for username in existing_users:
            logger.info(f"\n{'=' * 40}")
            logger.info(f"Rolling back user: {username}")
            logger.info(f"{'=' * 40}")
            
            try:
                rollback_user(username, connection, mysql_host)
                logger.info(f"✓ Successfully rolled back user: {username}")
            except Error as e:
                logger.error(f"✗ Failed to rollback user {username}: {e}")
                continue
        
        # Optional: Clean up files
        print("\n--- Cleanup Options ---")
        cleanup_key = input("Delete encryption key file? (y/n, default: n): ").lower().strip()
        if cleanup_key == 'y':
            delete_encryption_key()
        
        cleanup_logs = input("Delete log files? (y/n, default: n): ").lower().strip()
        if cleanup_logs == 'y':
            delete_log_files()
        
        logger.info("\n" + "=" * 60)
        logger.info("Rollback script completed")
        logger.info("=" * 60)
        
    finally:
        if connection.is_connected():
            connection.close()
            logger.info("MySQL connection closed")


if __name__ == "__main__":
    main()
