# server.py
"""
Serveur principal de l'application de messagerie sécurisée.
Gère les connexions clients, le routage des messages et la persistance des données.
"""

import socket
import threading
import logging
import json
from typing import Dict, Optional
from datetime import datetime

from config import SERVER_HOST, SERVER_PORT, BUFFER_SIZE, CONNECTION_TIMEOUT
from database import DatabaseManager
from encryption import EncryptionManager


# Configuration des logs
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ClientHandler:
    """
    Gère la communication avec un seul client dans un thread séparé.
    """
    
    def __init__(self, client_socket: socket.socket, 
                 address: tuple, 
                 server: 'Server'):
        """
        Initialise un gestionnaire de client.
        """
        self.client_socket = client_socket
        self.address = address
        self.server = server
        self.username = None
        self.user_id = None
        self.connected = True
        self.encryption = None
        # Chaque thread client a sa propre instance de DatabaseManager
        self.db = DatabaseManager()
        
    def handle(self):
        """
        Méthode principale du gestionnaire - s'exécute dans un thread séparé.
        """
        try:
            # Effectuer la poignée de main
            if not self._perform_handshake():
                return
            
            # Boucle principale de réception des messages
            while self.connected:
                try:
                    # Déchiffrer le message
                    try:
                        message = self._recv_message()
                    except socket.timeout:
                        continue
                    except (ConnectionError, ConnectionResetError, ConnectionAbortedError, OSError) as e:
                        logger.info(f"Client {self.username} déconnecté: {e}")
                        break
                    except Exception as e:
                        logger.error(f"Erreur de déchiffrement de {self.username}: {e}")
                        self._send_error("Échec du déchiffrement")
                        continue
                    
                    # Traiter le message
                    self._process_message(message)
                    
                except socket.timeout:
                    continue
                except ConnectionError as e:
                    logger.error(f"Erreur de connexion avec {self.username}: {e}")
                    break
                except Exception as e:
                    logger.error(f"Erreur inattendue avec {self.username}: {e}")
                    break
                    
        except Exception as e:
            logger.error(f"Erreur dans le gestionnaire client: {e}")
        finally:
            self._disconnect()
            # Fermer la connexion DB du thread
            self.db.close()
    
    def _perform_handshake(self) -> bool:
        """
        Effectue la poignée de main initiale avec le client.
        Version simplifiée et robuste.
        """
        try:
            # Étape 1: Recevoir le nom d'utilisateur
            username_data = self.client_socket.recv(BUFFER_SIZE)
            if not username_data:
                self._send_error("Aucun nom d'utilisateur reçu")
                return False
                
            username = username_data.decode('utf-8').strip()
            
            if not username:
                self._send_error("Nom d'utilisateur invalide")
                return False
            
            # Étape 2: établir le chiffrement pour pouvoir répondre proprement aux erreurs
            self.encryption = EncryptionManager()
            key_str = self.encryption.get_key().decode('utf-8')
            key_len = len(key_str)

            self.client_socket.sendall(f"{key_len:010d}".encode('utf-8'))
            self.client_socket.sendall(key_str.encode('utf-8'))

            ack = self.client_socket.recv(3)
            if ack != b'ACK':
                logger.error("Pas de confirmation du client")
                return False

            self.client_socket.settimeout(None)

            # Étape 3: Gérer l'utilisateur dans la base de données
            user_id = self.db.get_user_id(username)
            
            if user_id is not None:
                # L'utilisateur existe déjà
                if username in self.server.clients:
                    self._send_error("Cet utilisateur est déjà connecté !")
                    return False
                else:
                    self.user_id = user_id
                    self.username = username
                    self.db.update_user_activity(user_id)
                    logger.info(f"Utilisateur existant reconnecté: {username}")
            else:
                # Nouvel utilisateur
                self.user_id = self.db.add_user(username)
                if self.user_id is None:
                    self._send_error("Erreur lors de la création de l'utilisateur")
                    return False
                self.username = username
                logger.info(f"Nouvel utilisateur créé: {username}")
            
            # Étape 4: Enregistrer le client
            self.server.register_client(self)
            
            # Étape 5: Envoyer le message de bienvenue
            welcome_msg = f"Bienvenue {username} !" + (" (reconnecté)" if user_id is not None else "")
            self._send_message({
                'type': 'handshake_success',
                'message': welcome_msg
            })
            
            # Étape 6: Notifier les autres utilisateurs
            self.server.broadcast({
                'type': 'system',
                'message': f'{username} a rejoint le chat !'
            }, exclude=self)
            
            # Étape 7: Envoyer l'historique des messages publics
            recent_messages = self.db.get_public_messages(50)
            for msg in recent_messages:
                self._send_message({
                    'type': 'history',
                    'sender': msg['sender'],
                    'content': msg['content'],
                    'timestamp': msg['timestamp']
                })
            
            # Étape 8: Envoyer la liste des utilisateurs au nouveau client
            self._send_message({
                'type': 'user_list',
                'users': list(self.server.clients.keys())
            })
            
            # Étape 9: Diffuser la liste des utilisateurs mise à jour à tous les clients
            self.server.broadcast_user_list()
            
            logger.info(f"Client {username} (ID: {self.user_id}) connecté depuis {self.address}")
            return True
            
        except Exception as e:
            logger.error(f"Échec de la poignée de main: {e}")
            self._send_error(f"Échec de la poignée de main: {str(e)}")
            return False

    def _recv_exact(self, size: int) -> bytes:
        """
        Reçoit exactement size octets depuis le socket.
        """
        data = b''
        while len(data) < size:
            chunk = self.client_socket.recv(size - len(data))
            if not chunk:
                raise ConnectionError("Connexion fermée par le client")
            data += chunk
        return data

    def _recv_message(self) -> dict:
        """
        Reçoit un message chiffré précédé de sa longueur sur 10 chiffres.
        """
        length_data = self._recv_exact(10)
        length_text = length_data.decode('utf-8')

        if not length_text.isdigit():
            raise ValueError(f"Longueur de message invalide: {length_text!r}")

        message_length = int(length_text)
        encrypted_data = self._recv_exact(message_length)

        decrypted_data = self.encryption.decrypt(encrypted_data)
        if isinstance(decrypted_data, bytes):
            decrypted_data = decrypted_data.decode('utf-8')

        return json.loads(decrypted_data)
    
    def _process_message(self, message: dict):
        """
        Traite un message entrant.
        """
        msg_type = message.get('type', '')
        
        if msg_type == 'public':
            # Message public
            content = message.get('content', '')
            if content:
                # Sauvegarder dans la base de données
                self.db.save_message(
                    sender_id=self.user_id,
                    content=content,
                    is_public=True
                )
                
                # Diffuser à tous les clients (y compris l'expéditeur)
                self.server.broadcast({
                    'type': 'public',
                    'sender': self.username,
                    'content': content,
                    'timestamp': datetime.now().isoformat()
                }, exclude=None)  # Ne pas exclure l'expéditeur
        
        elif msg_type == 'private':
            # Message privé
            recipient = message.get('recipient', '')
            content = message.get('content', '')
            
            if recipient and content:
                recipient_id = self.db.get_user_id(recipient)
                if recipient_id is None:
                    self._send_error(f"Utilisateur {recipient} introuvable")
                    return
                
                # Sauvegarder dans la base de données
                self.db.save_message(
                    sender_id=self.user_id,
                    content=content,
                    recipient_id=recipient_id,
                    is_public=False
                )
                
                # Envoyer au destinataire
                self.server.send_private_message(
                    sender=self.username,
                    recipient=recipient,
                    content=content
                )
                
                # Confirmation à l'expéditeur
                self._send_message({
                    'type': 'private_confirm',
                    'recipient': recipient,
                    'content': content,
                    'timestamp': datetime.now().isoformat()
                })
        
        elif msg_type == 'get_history':
            # Demande d'historique
            target = message.get('target', '')
            try:
                limit = int(message.get('limit', 50))
            except (TypeError, ValueError):
                limit = 50
            limit = max(1, min(limit, 100))
            
            if target == 'public':
                history = self.db.get_public_messages(limit)
                self._send_message({
                    'type': 'history_response',
                    'target': 'public',
                    'messages': history
                })
            else:
                history = self.db.get_private_messages(
                    self.username, target, limit
                )
                self._send_message({
                    'type': 'history_response',
                    'target': target,
                    'messages': history
                })
        
        elif msg_type == 'get_users':
            # Demande de la liste des utilisateurs
            self._send_message({
                'type': 'user_list',
                'users': list(self.server.clients.keys())
            })
    
    def _send_message(self, message: dict):
        """
        Envoie un message au client.
        """
        try:
            if self.encryption is None:
                logger.error(f"Tentative d'envoi sans chiffrement pour {self.username}")
                return
            
            # Convertir le message en JSON
            json_data = json.dumps(message)
            
            # Chiffrer le message
            encrypted_data = self.encryption.encrypt(json_data)
            
            if isinstance(encrypted_data, str):
                encrypted_data = encrypted_data.encode('utf-8')

            # Envoyer la longueur puis le message chiffré complet.
            length = f"{len(encrypted_data):010d}".encode('utf-8')
            self.client_socket.sendall(length + encrypted_data)
            
        except (ConnectionError, ConnectionResetError, ConnectionAbortedError, OSError) as e:
            logger.info(f"Envoi impossible à {self.username}, client déconnecté: {e}")
            self.connected = False
        except Exception as e:
            logger.error(f"Erreur d'envoi à {self.username}: {e}")
            self.connected = False
    
    def _send_error(self, error_message: str):
        """
        Envoie un message d'erreur au client.
        """
        self._send_message({
            'type': 'error',
            'message': error_message
        })
    
    def _disconnect(self):
        """
        Gère la déconnexion du client.
        """
        if self.connected:
            self.connected = False
            self.server.unregister_client(self)
            try:
                self.client_socket.close()
            except Exception:
                pass
            
            if self.username:
                logger.info(f"Client {self.username} déconnecté")
                self.server.broadcast({
                    'type': 'system',
                    'message': f'{self.username} a quitté le chat.'
                }, exclude=self)
                # Diffuser la liste des utilisateurs mise à jour
                self.server.broadcast_user_list()
    
    def send_message(self, message: dict):
        """
        Envoie un message à ce client (méthode publique).
        """
        self._send_message(message)


class Server:
    """
    Serveur principal qui gère toutes les connexions clients.
    """
    
    def __init__(self, host: str = SERVER_HOST, port: int = SERVER_PORT):
        """
        Initialise le serveur.
        """
        self.host = host
        self.port = port
        # DatabaseManager pour le thread principal (initialisation)
        self.db = DatabaseManager()
        self.clients: Dict[str, ClientHandler] = {}
        self.client_lock = threading.Lock()
        self.running = False
        
        # Socket serveur
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.settimeout(1.0)
        
        logger.info(f"Serveur initialisé sur {host}:{port}")
    
    def start(self):
        """
        Démarre le serveur et accepte les connexions.
        """
        try:
            self.server_socket.bind((self.host, self.port))
            self.server_socket.listen(10)
            self.running = True
            logger.info(f"Serveur à l'écoute sur {self.host}:{self.port}")
            
            while self.running:
                try:
                    client_socket, address = self.server_socket.accept()
                    client_socket.settimeout(CONNECTION_TIMEOUT)
                    
                    handler = ClientHandler(client_socket, address, self)
                    thread = threading.Thread(
                        target=handler.handle,
                        daemon=True,
                        name=f"Client-{address[0]}:{address[1]}"
                    )
                    thread.start()
                    
                except socket.timeout:
                    continue
                except Exception as e:
                    if self.running:
                        logger.error(f"Erreur d'acceptation: {e}")
                        
        except Exception as e:
            logger.error(f"Erreur du serveur: {e}")
        finally:
            self.shutdown()
    
    def register_client(self, client: ClientHandler):
        """
        Enregistre un nouveau client.
        """
        with self.client_lock:
            self.clients[client.username] = client
            logger.info(f"Client {client.username} enregistré. Total: {len(self.clients)}")
    
    def unregister_client(self, client: ClientHandler):
        """
        Désenregistre un client.
        """
        with self.client_lock:
            if client.username and client.username in self.clients:
                del self.clients[client.username]
                logger.info(f"Client {client.username} désenregistré. Total: {len(self.clients)}")
    
    def broadcast(self, message: dict, exclude: ClientHandler = None):
        """
        Diffuse un message à tous les clients connectés.
        """
        with self.client_lock:
            for username, client in self.clients.items():
                if client != exclude and client.connected:
                    try:
                        client.send_message(message)
                    except Exception as e:
                        logger.error(f"Erreur de diffusion à {username}: {e}")
                        client.connected = False
    
    def broadcast_user_list(self):
        """
        Diffuse la liste des utilisateurs connectés à tous les clients.
        """
        with self.client_lock:
            users = list(self.clients.keys())
            for username, client in self.clients.items():
                if client.connected:
                    try:
                        client.send_message({
                            'type': 'user_list',
                            'users': users
                        })
                    except Exception as e:
                        logger.error(f"Erreur d'envoi de la liste à {username}: {e}")
                        client.connected = False
    
    def send_private_message(self, sender: str, recipient: str, content: str):
        """
        Envoie un message privé.
        """
        with self.client_lock:
            if recipient in self.clients:
                try:
                    self.clients[recipient].send_message({
                        'type': 'private',
                        'sender': sender,
                        'content': content,
                        'timestamp': datetime.now().isoformat()
                    })
                except Exception as e:
                    logger.error(f"Erreur d'envoi privé à {recipient}: {e}")
                    self.clients[recipient].connected = False
            else:
                logger.info(f"Destinataire {recipient} non connecté. Message stocké.")
    
    def shutdown(self):
        """
        Arrête proprement le serveur.
        """
        self.running = False
        
        # Déconnecter tous les clients sans rappeler unregister_client sous le même verrou.
        with self.client_lock:
            clients = list(self.clients.items())
            self.clients.clear()

        for username, client in clients:
            try:
                client.connected = False
                client.client_socket.close()
            except Exception as e:
                logger.error(f"Erreur de déconnexion de {username}: {e}")
        
        # Fermer le socket
        if self.server_socket:
            try:
                self.server_socket.close()
            except Exception:
                pass
        
        # Fermer la base de données
        if self.db:
            self.db.close()
        
        logger.info("Arrêt du serveur terminé")


def main():
    """
    Point d'entrée principal du serveur.
    """
    try:
        print("╔══════════════════════════════════════════════════════╗")
        print("║        ✦ Serveur Chat Sécurisé                     ║")
        print("╠══════════════════════════════════════════════════════╣")
        print("║  Démarrage du serveur sur localhost:8888...         ║")
        print("║  Appuyez sur Ctrl+C pour arrêter                   ║")
        print("╚══════════════════════════════════════════════════════╝")
        
        server = Server()
        server.start()
    except KeyboardInterrupt:
        print("\n\n✦ Arrêt du serveur terminé")
    except Exception as e:
        print(f"\n❌ Erreur du serveur : {e}")


if __name__ == '__main__':
    main()
