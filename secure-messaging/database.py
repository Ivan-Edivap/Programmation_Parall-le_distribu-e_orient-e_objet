# database.py
"""
Module de base de données pour le stockage persistant.
Utilise SQLite avec gestion thread-safe.
"""

import sqlite3
import threading
from typing import List, Tuple, Optional, Dict
from config import DATABASE_PATH


class DatabaseManager:
    """
    Gère toutes les opérations de la base de données.
    Thread-safe avec une connexion par thread.
    """
    
    def __init__(self, db_path: str = DATABASE_PATH):
        """
        Initialise la connexion à la base de données.
        """
        self.db_path = db_path
        self.local = threading.local()
        self._create_tables()
    
    def _get_connection(self):
        """
        Obtient une connexion pour le thread actuel.
        Crée une nouvelle connexion si nécessaire.
        """
        if not hasattr(self.local, 'connection') or self.local.connection is None:
            self.local.connection = sqlite3.connect(self.db_path)
            self.local.connection.row_factory = sqlite3.Row
        return self.local.connection
    
    def _get_cursor(self):
        """
        Obtient un curseur pour le thread actuel.
        """
        conn = self._get_connection()
        return conn.cursor()
    
    def _create_tables(self):
        """
        Crée les tables si elles n'existent pas.
        Utilise une connexion temporaire pour l'initialisation.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Table des utilisateurs
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Table des messages
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER,
                recipient_id INTEGER,
                content TEXT NOT NULL,
                is_public BOOLEAN DEFAULT 1,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (sender_id) REFERENCES users(id),
                FOREIGN KEY (recipient_id) REFERENCES users(id)
            )
        ''')
        
        # Index pour améliorer les performances
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_messages_timestamp 
            ON messages(timestamp DESC)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_messages_sender 
            ON messages(sender_id)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_messages_recipient 
            ON messages(recipient_id)
        ''')
        
        conn.commit()
        conn.close()
    
    def add_user(self, username: str) -> Optional[int]:
        """
        Ajoute un nouvel utilisateur.
        """
        try:
            cursor = self._get_cursor()
            cursor.execute(
                'INSERT INTO users (username) VALUES (?)',
                (username,)
            )
            self._get_connection().commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None
    
    def get_user_id(self, username: str) -> Optional[int]:
        """
        Récupère l'ID d'un utilisateur par son nom.
        """
        cursor = self._get_cursor()
        cursor.execute(
            'SELECT id FROM users WHERE username = ?',
            (username,)
        )
        result = cursor.fetchone()
        return result['id'] if result else None
    
    def get_or_create_user(self, username: str) -> int:
        """
        Récupère ou crée un utilisateur.
        """
        user_id = self.get_user_id(username)
        if user_id is None:
            user_id = self.add_user(username)
        return user_id
    
    def update_user_activity(self, user_id: int):
        """
        Met à jour la date de dernière activité d'un utilisateur.
        """
        cursor = self._get_cursor()
        cursor.execute(
            'UPDATE users SET last_active = CURRENT_TIMESTAMP WHERE id = ?',
            (user_id,)
        )
        self._get_connection().commit()
    
    def get_user_by_id(self, user_id: int) -> Optional[Dict]:
        """
        Récupère les informations d'un utilisateur par son ID.
        """
        cursor = self._get_cursor()
        cursor.execute(
            'SELECT id, username, created_at, last_active FROM users WHERE id = ?',
            (user_id,)
        )
        result = cursor.fetchone()
        return dict(result) if result else None
    
    def save_message(self, sender_id: int, content: str, 
                     recipient_id: int = None, is_public: bool = True) -> int:
        """
        Sauvegarde un message dans la base de données.
        """
        cursor = self._get_cursor()
        cursor.execute('''
            INSERT INTO messages 
            (sender_id, recipient_id, content, is_public)
            VALUES (?, ?, ?, ?)
        ''', (sender_id, recipient_id, content, is_public))
        self._get_connection().commit()
        return cursor.lastrowid
    
    def get_public_messages(self, limit: int = 50) -> List[Dict]:
        """
        Récupère les derniers messages publics.
        """
        cursor = self._get_cursor()
        cursor.execute('''
            SELECT *
            FROM (
                SELECT 
                    m.id,
                    u.username as sender,
                    m.content,
                    m.timestamp
                FROM messages m
                JOIN users u ON m.sender_id = u.id
                WHERE m.is_public = 1
                ORDER BY m.timestamp DESC
                LIMIT ?
            )
            ORDER BY timestamp ASC
        ''', (limit,))
        results = cursor.fetchall()
        return [dict(row) for row in results]
    
    def get_private_messages(self, user1: str, user2: str, 
                             limit: int = 50) -> List[Dict]:
        """
        Récupère les messages privés entre deux utilisateurs.
        """
        cursor = self._get_cursor()
        cursor.execute('''
            SELECT *
            FROM (
                SELECT 
                    m.id,
                    u1.username as sender,
                    u2.username as recipient,
                    m.content,
                    m.timestamp
                FROM messages m
                JOIN users u1 ON m.sender_id = u1.id
                JOIN users u2 ON m.recipient_id = u2.id
                WHERE (u1.username = ? AND u2.username = ?)
                   OR (u1.username = ? AND u2.username = ?)
                ORDER BY m.timestamp DESC
                LIMIT ?
            )
            ORDER BY timestamp ASC
        ''', (user1, user2, user2, user1, limit))
        results = cursor.fetchall()
        return [dict(row) for row in results]
    
    def get_all_users(self) -> List[Dict]:
        """
        Récupère tous les utilisateurs enregistrés.
        """
        cursor = self._get_cursor()
        cursor.execute('''
            SELECT id, username, created_at, last_active
            FROM users
            ORDER BY username
        ''')
        results = cursor.fetchall()
        return [dict(row) for row in results]
    
    def is_username_available(self, username: str) -> bool:
        """
        Vérifie si un nom d'utilisateur est disponible.
        """
        cursor = self._get_cursor()
        cursor.execute(
            'SELECT id FROM users WHERE username = ?',
            (username,)
        )
        return cursor.fetchone() is None
    
    def delete_user(self, username: str) -> bool:
        """
        Supprime un utilisateur et tous ses messages.
        """
        cursor = self._get_cursor()
        
        user_id = self.get_user_id(username)
        if user_id is None:
            return False
        
        cursor.execute(
            'DELETE FROM messages WHERE sender_id = ? OR recipient_id = ?',
            (user_id, user_id)
        )
        
        cursor.execute(
            'DELETE FROM users WHERE id = ?',
            (user_id,)
        )
        
        self._get_connection().commit()
        return True
    
    def clear_all_messages(self):
        """
        Supprime tous les messages de la base de données.
        """
        cursor = self._get_cursor()
        cursor.execute('DELETE FROM messages')
        self._get_connection().commit()
    
    def close(self):
        """
        Ferme la connexion à la base de données pour le thread actuel.
        """
        if hasattr(self.local, 'connection') and self.local.connection:
            self.local.connection.close()
            self.local.connection = None
