# config.py
"""
Configuration de l'application de messagerie sécurisée.
"""

# Configuration du serveur
SERVER_HOST = '127.0.0.1'
SERVER_PORT = 8888
BUFFER_SIZE = 4096

# Configuration de la base de données
DATABASE_PATH = 'chat_app.db'

# Timeout de connexion (secondes)
CONNECTION_TIMEOUT = 30

# Limites d'historique
MAX_HISTORY_PUBLIC = 50
MAX_HISTORY_PRIVATE = 50