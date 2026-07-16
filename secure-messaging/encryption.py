# encryption.py

"""
Module de chiffrement sécurisé pour la messagerie.
Utilise Fernet (AES-128 en mode CBC avec HMAC-SHA256) pour le chiffrement.
"""

import base64
import os
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class EncryptionManager:
    """
    Gère le chiffrement/déchiffrement des messages.
    """
    
    def __init__(self, key: str = None):
        """
        Initialise le gestionnaire de chiffrement.
        
        Args:
            key (str, optional): Clé de chiffrement existante (au format base64).
                                 Si None, une nouvelle clé est générée.
        """
        if key is not None:
            # Si une clé est fournie, l'utiliser
            self.key = key.encode('utf-8')
        else:
            # Générer une nouvelle clé
            self.key = Fernet.generate_key()
        
        # Initialiser le cipher Fernet avec la clé
        self.cipher = Fernet(self.key)
    
    @classmethod
    def from_password(cls, password: str, salt: bytes = None):
        """
        Crée un gestionnaire de chiffrement à partir d'un mot de passe.
        
        Args:
            password (str): Mot de passe
            salt (bytes, optional): Sel pour le dérivé de clé
        
        Returns:
            EncryptionManager: Instance du gestionnaire
        """
        if salt is None:
            salt = os.urandom(16)
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return cls(key.decode('utf-8'))
    
    def encrypt(self, data: str) -> bytes:
        """
        Chiffre une chaîne de caractères.
        
        Args:
            data (str): Données à chiffrer
        
        Returns:
            bytes: Données chiffrées
        """
        if isinstance(data, str):
            data = data.encode('utf-8')
        return self.cipher.encrypt(data)
    
    def decrypt(self, encrypted_data: bytes) -> str:
        """
        Déchiffre des données.
        
        Args:
            encrypted_data (bytes): Données chiffrées
        
        Returns:
            str: Données déchiffrées
        """
        try:
            decrypted = self.cipher.decrypt(encrypted_data)
            return decrypted.decode('utf-8')
        except Exception as e:
            raise ValueError(f"Échec du déchiffrement: {e}")
    
    def get_key(self) -> bytes:
        """
        Retourne la clé de chiffrement.
        
        Returns:
            bytes: Clé de chiffrement
        """
        return self.key
    
    def encrypt_bytes(self, data: bytes) -> bytes:
        """
        Chiffre des données bytes.
        
        Args:
            data (bytes): Données à chiffrer
        
        Returns:
            bytes: Données chiffrées
        """
        return self.cipher.encrypt(data)
    
    def decrypt_bytes(self, encrypted_data: bytes) -> bytes:
        """
        Déchiffre des données bytes.
        
        Args:
            encrypted_data (bytes): Données chiffrées
        
        Returns:
            bytes: Données déchiffrées
        """
        return self.cipher.decrypt(encrypted_data)