#!/usr/bin/env python3
"""
Script to create MySQL users, databases, grant privileges, and store encrypted passwords.
Each step is logged.
"""

import mysql.connector
from mysql.connector import Error
from cryptography.fernet import Fernet
import logging
import getpass
import sys
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('setup_users.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


def generate_encryption_key() -> bytes:
    """Generate a new Fernet encryption key."""
    key = Fernet.generate_key()
    logger.info("Encryption key generated")
    return key


def load_encryption_key(key_file: str = 'encryption.key') -> bytes:
    """Load encryption key from file or generate a new one."""
    try:
        with open(key_file, 'rb') as f:
            key = f.read()
        logger.info(f"Encryption key loaded from {key_file}")
        return key
    except FileNotFoundError:
        key = generate_encryption_key()
        with open(key_file, 'wb') as f:
            f.write(key)
        logger.info(f"Encryption key saved to {key_file}")
        return key


def encrypt_password(password: str, key: bytes) -> str:
    """Encrypt password using Fernet encryption."""
    f = Fernet(key)
    encrypted = f.encrypt(password.encode('utf-8'))
    logger.info("Password encrypted")
    return encrypted.decode('utf-8')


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


def create_user(cursor, username: str, password: str, host: str = 'localhost'):
    """Create a MySQL user."""
    try:
        cursor.execute(f"CREATE USER IF NOT EXISTS '{username}'@'{host}' IDENTIFIED BY %s", (password,))
        logger.info(f"User '{username}'@'{host}' created successfully")
    except Error as e:
        logger.error(f"Error creating user {username}: {e}")
        raise


def create_database(cursor, db_name: str):
    """Create a database."""
    try:
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        logger.info(f"Database '{db_name}' created successfully")
    except Error as e:
        logger.error(f"Error creating database {db_name}: {e}")
        raise


def grant_privileges(cursor, username: str, db_name: str, host: str = 'localhost'):
    """Grant all privileges on database to user."""
    try:
        cursor.execute(f"GRANT ALL PRIVILEGES ON `{db_name}`.* TO '{username}'@'{host}'")
        cursor.execute("FLUSH PRIVILEGES")
        logger.info(f"Privileges granted to '{username}'@'{host}' on database '{db_name}'")
    except Error as e:
        logger.error(f"Error granting privileges: {e}")
        raise


def create_password_table(cursor, db_name: str, username: str, encrypted_password: str):
    """Create password table in user's database and store encrypted password."""
    try:
        cursor.execute(f"USE `{db_name}`")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS credentials (
                id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(255) NOT NULL,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute(
            "INSERT INTO credentials (username, password) VALUES (%s, %s)",
            (username, encrypted_password)
        )
        logger.info(f"Password table created and credentials stored in database '{db_name}'")
    except Error as e:
        logger.error(f"Error creating password table in {db_name}: {e}")
        raise


def setup_user(username: str, user_password: str, connection, encryption_key: bytes, host: str = 'localhost'):
    """Complete setup for a single user."""
    db_name = f"{username}_db"
    cursor = connection.cursor()
    
    try:
        # Step 1: Create user
        create_user(cursor, username, user_password, host)
        connection.commit()
        
        # Step 2: Create database
        create_database(cursor, db_name)
        connection.commit()
        
        # Step 3: Grant privileges
        grant_privileges(cursor, username, db_name, host)
        connection.commit()
        
        # Step 4: Encrypt password and store in user's database
        encrypted_password = encrypt_password(user_password, encryption_key)
        create_password_table(cursor, db_name, username, encrypted_password)
        connection.commit()
        
        logger.info(f"Setup completed for user: {username}")
        
    except Error as e:
        logger.error(f"Error setting up user {username}: {e}")
        connection.rollback()
        raise
    finally:
        cursor.close()


def main():
    """Main function to set up MySQL users."""
    logger.info("=" * 60)
    logger.info("Starting MySQL User Setup Script")
    logger.info("=" * 60)
    
    # MySQL connection parameters
    mysql_host = input("Enter MySQL host (default: localhost): ") or 'localhost'
    mysql_port = int(input("Enter MySQL port (default: 3306): ") or '3306')
    mysql_root_user = input("Enter MySQL root user (default: root): ") or 'root'
    mysql_root_password = getpass.getpass("Enter MySQL root password: ")
    
    # Load or generate encryption key
    encryption_key = load_encryption_key()
    
    # Connect to MySQL
    try:
        connection = connect_to_mysql(mysql_host, mysql_root_user, mysql_root_password, mysql_port)
    except Error as e:
        logger.error(f"Failed to connect to MySQL: {e}")
        sys.exit(1)
    
    try:
        # Get list of users to create
        print("\nEnter usernames to create (comma-separated):")
        usernames_input = input("> ")
        usernames = [u.strip() for u in usernames_input.split(',') if u.strip()]
        
        if not usernames:
            logger.warning("No usernames provided. Exiting.")
            sys.exit(0)
        
        logger.info(f"Users to create: {usernames}")
        
        # Setup each user
        for username in usernames:
            logger.info(f"\n{'=' * 40}")
            logger.info(f"Setting up user: {username}")
            logger.info(f"{'=' * 40}")
            
            user_password = getpass.getpass(f"Enter password for {username}: ")
            confirm_password = getpass.getpass(f"Confirm password for {username}: ")
            
            if user_password != confirm_password:
                logger.error(f"Passwords do not match for user {username}. Skipping.")
                continue
            
            try:
                setup_user(username, user_password, connection, encryption_key)
                logger.info(f"✓ Successfully set up user: {username}")
            except Error as e:
                logger.error(f"✗ Failed to set up user {username}: {e}")
                continue
        
        logger.info("\n" + "=" * 60)
        logger.info("Setup script completed")
        logger.info("=" * 60)
        
    finally:
        if connection.is_connected():
            connection.close()
            logger.info("MySQL connection closed")


if __name__ == "__main__":
    main()
