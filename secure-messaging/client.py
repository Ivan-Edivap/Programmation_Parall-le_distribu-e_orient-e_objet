# client.py
"""
Client de messagerie sécurisée avec interface graphique moderne en français.
"""

import socket
import threading
import json
import tkinter as tk
from tkinter import scrolledtext, messagebox, font
from datetime import datetime
from typing import List, Dict, Optional

from config import SERVER_HOST, SERVER_PORT, BUFFER_SIZE
from encryption import EncryptionManager


class ModernChatClient:
    COLORS = {
        "bg_dark": "#1a1a2e",
        "bg_medium": "#16213e",
        "bg_light": "#0f3460",
        "accent": "#e94560",
        "accent_hover": "#c73e54",
        "text_primary": "#ffffff",
        "text_secondary": "#a8b2d1",
        "text_muted": "#6b7fa8",
        "message_self": "#e94560",
        "message_other": "#1a3a6a",
        "message_system": "#2d4059",
        "border": "#2a3a5a",
        "input_bg": "#1e2d4a",
        "online": "#4ade80",
        "offline": "#94a3b8",
        "private": "#ffd700",
        "private_bg": "#2a2a1a",
    }

    def __init__(self, host: str = SERVER_HOST, port: int = SERVER_PORT):
        self.host = host
        self.port = port

        self.socket = None
        self.encryption = None

        self.username = None
        self.connected = False

        self.receive_thread = None
        self.message_history = []
        self.online_users: List[str] = []
        self.current_private_recipient: Optional[str] = None
        self._sent_private_messages: set = set()
        self._last_displayed_date = None
        self._pending_welcome_message = None

        self._setup_gui()
        self._connect_to_server()

        self.root.mainloop()

    def _setup_gui(self):
        self.root = tk.Tk()
        self.root.title("✦ Chat Sécurisé")
        self.root.geometry("1000x650")
        self.root.configure(bg=self.COLORS["bg_dark"])
        self.root.minsize(800, 500)

        self.font_family = "Segoe UI" if "Segoe UI" in font.families() else "Helvetica"

        self.message_font = (self.font_family, 10)
        self.input_font = (self.font_family, 10)
        self.user_font = (self.font_family, 9)

        self._create_widgets()
        self._setup_styles()

        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

    def _create_widgets(self):
        main = tk.Frame(self.root, bg=self.COLORS["bg_dark"])
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        header = tk.Frame(main, bg=self.COLORS["bg_medium"], height=50)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        tk.Label(
            header,
            text="✦ Chat Sécurisé",
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["accent"],
            font=(self.font_family, 16, "bold"),
        ).pack(side=tk.LEFT, padx=15)

        self.private_indicator = tk.Label(
            header,
            text="",
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["private"],
            font=(self.font_family, 10, "bold"),
        )
        self.private_indicator.pack(side=tk.LEFT, padx=10)

        self.status_dot = tk.Label(
            header,
            text="●",
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["offline"],
        )
        self.status_dot.pack(side=tk.RIGHT, padx=5)

        self.status_label = tk.Label(
            header,
            text="Déconnecté",
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["text_secondary"],
        )
        self.status_label.pack(side=tk.RIGHT)

        self.username_label = tk.Label(
            header,
            text="",
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["text_secondary"],
        )
        self.username_label.pack(side=tk.RIGHT, padx=10)

        body = tk.Frame(main, bg=self.COLORS["bg_dark"])
        body.pack(fill=tk.BOTH, expand=True, pady=10)

        left = tk.Frame(body, bg=self.COLORS["bg_dark"])
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.message_display = scrolledtext.ScrolledText(
            left,
            wrap=tk.WORD,
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["text_primary"],
            font=self.message_font,
            relief=tk.FLAT,
        )
        self.message_display.pack(fill=tk.BOTH, expand=True)

        self.message_display.tag_config("system", foreground=self.COLORS["text_secondary"])
        self.message_display.tag_config("self", foreground=self.COLORS["accent"])
        self.message_display.tag_config("other", foreground="white")
        self.message_display.tag_config("private_self", foreground="#ffcc00", background="#2a2a1a")
        self.message_display.tag_config("private_other", foreground="#00ffff", background="#1a2a2a")
        self.message_display.tag_config("timestamp", foreground="#6b7fa8")
        self.message_display.tag_config("username_highlight", foreground="#00ff99")
        self.message_display.tag_config("history", foreground="#8a8a8a")
        self.message_display.tag_config(
            "date_separator",
            foreground=self.COLORS["text_primary"],
            background=self.COLORS["bg_light"],
            justify=tk.CENTER,
            spacing1=8,
            spacing3=8,
        )
        self.message_display.config(state=tk.DISABLED)

        right = tk.Frame(body, bg=self.COLORS["bg_medium"], width=220)
        right.pack(side=tk.RIGHT, fill=tk.BOTH)
        right.pack_propagate(False)

        self.users_title = tk.Label(
            right,
            text="👥 En ligne (0)",
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["text_primary"],
            font=(self.font_family, 12, "bold"),
        )
        self.users_title.pack(pady=10)

        tk.Frame(right, bg=self.COLORS["border"], height=2).pack(fill=tk.X, padx=10)

        users_frame = tk.Frame(right, bg=self.COLORS["bg_medium"])
        users_frame.pack(fill=tk.BOTH, expand=True, pady=10)

        canvas = tk.Canvas(users_frame, bg=self.COLORS["bg_medium"], highlightthickness=0)
        scrollbar = tk.Scrollbar(users_frame, orient=tk.VERTICAL, command=canvas.yview)
        self.users_list_frame = tk.Frame(canvas, bg=self.COLORS["bg_medium"])

        self.users_list_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )

        canvas.create_window((0, 0), window=self.users_list_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.user_labels: Dict[str, tk.Label] = {}
        self.user_buttons: Dict[str, tk.Button] = {}

        input_frame = tk.Frame(main, bg=self.COLORS["bg_dark"], height=60)
        input_frame.pack(fill=tk.X, pady=(5, 0))
        input_frame.pack_propagate(False)

        self.input_field = tk.Text(
            input_frame,
            bg=self.COLORS["input_bg"],
            fg=self.COLORS["text_primary"],
            font=self.input_font,
            relief=tk.FLAT,
            height=2,
            wrap=tk.WORD,
        )
        self.input_field.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        self.input_field.bind("<Return>", self._on_enter)
        self.input_field.bind("<Shift-Return>", lambda e: None)

        self.send_button = tk.Button(
            input_frame,
            text="Envoyer",
            bg=self.COLORS["accent"],
            fg="white",
            font=(self.font_family, 10, "bold"),
            relief=tk.FLAT,
            padx=20,
            pady=5,
            command=self._send_message,
        )
        self.send_button.pack(side=tk.RIGHT)

        self.cancel_private_button = tk.Button(
            input_frame,
            text="✕ Annuler privé",
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["text_secondary"],
            font=(self.font_family, 9),
            relief=tk.FLAT,
            padx=10,
            pady=5,
            command=self._cancel_private_mode,
        )
        self.cancel_private_button.pack(side=tk.RIGHT, padx=5)
        self.cancel_private_button.pack_forget()

    def _setup_styles(self):
        pass

    def _recv_exact(self, size: int) -> bytes:
        data = b""

        while len(data) < size:
            chunk = self.socket.recv(size - len(data))

            if not chunk:
                raise ConnectionError("Connexion fermée par le serveur")

            data += chunk

        return data

    def _send_encrypted_json(self, data: dict):
        json_data = json.dumps(data)
        encrypted = self.encryption.encrypt(json_data)

        if isinstance(encrypted, str):
            encrypted = encrypted.encode("utf-8")

        length = f"{len(encrypted):010d}".encode("utf-8")
        self.socket.sendall(length + encrypted)

    def _recv_encrypted_json(self) -> dict:
        length_data = self._recv_exact(10)
        length_text = length_data.decode("utf-8")

        if not length_text.isdigit():
            raise ValueError(f"Longueur de message invalide: {length_text!r}")

        message_length = int(length_text)
        encrypted = self._recv_exact(message_length)

        decrypted = self.encryption.decrypt(encrypted)

        if isinstance(decrypted, bytes):
            decrypted = decrypted.decode("utf-8")

        return json.loads(decrypted)

    def _connect_to_server(self):
        try:
            self.username = self._get_username()

            if not self.username:
                messagebox.showerror("Erreur", "Nom d'utilisateur requis")
                self.root.quit()
                return

            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(10.0)
            self.socket.connect((self.host, self.port))

            self.socket.sendall(self.username.encode("utf-8"))

            key_len_data = self._recv_exact(10)
            key_len = int(key_len_data.decode("utf-8"))

            key_data = self._recv_exact(key_len)
            key_str = key_data.decode("utf-8")

            self.encryption = EncryptionManager(key_str)

            self.socket.sendall(b"ACK")

            welcome_msg = self._recv_encrypted_json()

            if welcome_msg.get("type") == "error":
                raise Exception(welcome_msg.get("message", "Erreur serveur"))

            if welcome_msg.get("type") != "handshake_success":
                raise Exception("Message de bienvenue invalide")

            self._pending_welcome_message = welcome_msg.get("message", "Bienvenue !")

            self.connected = True
            self._update_status(True)
            self.username_label.config(text=f"@{self.username}")

            self.socket.settimeout(None)

            self.receive_thread = threading.Thread(
                target=self._receive_messages,
                daemon=True,
            )
            self.receive_thread.start()

            self._send_json({"type": "get_users"})

        except Exception as e:
            messagebox.showerror("Erreur de connexion", f"Impossible de se connecter: {e}")
            self.root.quit()

    def _get_username(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Connexion")
        dialog.geometry("400x200")
        dialog.configure(bg=self.COLORS["bg_dark"])
        dialog.transient(self.root)
        dialog.grab_set()

        dialog.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() - 400) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - 200) // 2
        dialog.geometry(f"+{x}+{y}")

        tk.Label(
            dialog,
            text="✦ Entrez votre nom d'utilisateur",
            bg=self.COLORS["bg_dark"],
            fg=self.COLORS["text_primary"],
            font=(self.font_family, 14, "bold"),
        ).pack(pady=30)

        entry = tk.Entry(
            dialog,
            bg=self.COLORS["input_bg"],
            fg=self.COLORS["text_primary"],
            font=(self.font_family, 12),
            relief=tk.FLAT,
            width=30,
        )
        entry.pack(pady=10)

        result = {"username": None}

        def on_ok():
            username = entry.get().strip()

            if username:
                result["username"] = username
                dialog.destroy()
            else:
                messagebox.showerror("Erreur", "Veuillez entrer un nom d'utilisateur")

        def on_cancel():
            dialog.destroy()

        button_frame = tk.Frame(dialog, bg=self.COLORS["bg_dark"])
        button_frame.pack(pady=20)

        tk.Button(
            button_frame,
            text="Se connecter",
            bg=self.COLORS["accent"],
            fg="white",
            font=(self.font_family, 10, "bold"),
            relief=tk.FLAT,
            padx=20,
            command=on_ok,
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            button_frame,
            text="Annuler",
            bg=self.COLORS["bg_medium"],
            fg=self.COLORS["text_secondary"],
            font=(self.font_family, 10),
            relief=tk.FLAT,
            padx=20,
            command=on_cancel,
        ).pack(side=tk.LEFT, padx=5)

        entry.bind("<Return>", lambda e: on_ok())
        entry.focus()

        self.root.wait_window(dialog)

        return result["username"]

    def _receive_messages(self):
        while self.connected:
            try:
                message = self._recv_encrypted_json()
                self._handle_message(message)

            except ConnectionError:
                break

            except json.JSONDecodeError as e:
                print(f"Erreur JSON: {type(e).__name__}: {repr(e)}")
                continue

            except ValueError as e:
                print(f"Erreur de déchiffrement ou format: {type(e).__name__}: {repr(e)}")
                continue

            except Exception as e:
                print(f"Erreur de traitement: {type(e).__name__}: {repr(e)}")
                continue

        self._disconnect()

    def _handle_message(self, message: dict):
        msg_type = message.get("type", "")

        if msg_type == "public":
            self._display_pending_welcome()
            sender = message.get("sender", "Inconnu")
            content = message.get("content", "")
            timestamp = message.get("timestamp", datetime.now().isoformat())
            tag = "self" if sender == self.username else "other"
            self._display_message(f"{sender}: {content}", tag, timestamp=timestamp)

        elif msg_type == "private":
            self._display_pending_welcome()
            sender = message.get("sender", "Inconnu")
            content = message.get("content", "")
            timestamp = message.get("timestamp", datetime.now().isoformat())

            self._display_message(
                f"🔒 {sender} (privé): {content}",
                "private_other",
                timestamp=timestamp,
            )

            if not self.root.focus_get():
                self.root.title("✦ Nouveau message privé !")

        elif msg_type == "private_confirm":
            self._display_pending_welcome()
            recipient = message.get("recipient", "Inconnu")
            content = message.get("content", "")
            timestamp = message.get("timestamp", datetime.now().isoformat())

            msg_id = f"{recipient}:{content}:{timestamp}"

            if msg_id not in self._sent_private_messages:
                self._sent_private_messages.add(msg_id)
                self._display_message(
                    f"🔒 Vous ➜ {recipient} (privé): {content}",
                    "private_self",
                    timestamp=timestamp,
                )

        elif msg_type == "system":
            self._display_pending_welcome()
            msg = message.get("message", "")
            self._display_message(msg, "system")

        elif msg_type == "history":
            sender = message.get("sender", "Inconnu")
            content = message.get("content", "")
            timestamp = message.get("timestamp", "")
            self._display_message(f"{sender}: {content}", "history", timestamp=timestamp)

        elif msg_type == "history_response":
            messages = message.get("messages", [])
            target = message.get("target", "")

            if not messages:
                if target == "public":
                    self._display_message("Aucun historique public.", "system")
                else:
                    self._display_message(f"Aucun historique privé avec {target}.", "system")
                return

            if target == "public":
                self._display_message("Historique public :", "system")
            else:
                self._display_message(f"Historique privé avec {target} :", "system")

            for msg in messages:
                sender = msg.get("sender", "Inconnu")
                content = msg.get("content", "")
                timestamp = msg.get("timestamp", "")

                if target == "public":
                    self._display_message(
                        f"{sender}: {content}",
                        "history",
                        timestamp=timestamp,
                    )
                else:
                    recipient = msg.get("recipient", target)
                    if sender == self.username:
                        text = f"Vous -> {recipient}: {content}"
                    elif recipient == self.username:
                        text = f"{sender} -> Vous: {content}"
                    else:
                        text = f"{sender} -> {recipient}: {content}"

                    self._display_message(text, "history", timestamp=timestamp)

        elif msg_type == "user_list":
            self._display_pending_welcome()
            users = message.get("users", [])
            self._update_user_list(users)

        elif msg_type == "error":
            self._display_pending_welcome()
            self._display_message(f"⚠ {message.get('message', 'Erreur')}", "system")

        elif msg_type == "handshake_success":
            pass

    def _display_pending_welcome(self):
        if self._pending_welcome_message:
            self._display_message(self._pending_welcome_message, "system")
            self._pending_welcome_message = None

    def _send_message(self):
        if not self.connected:
            messagebox.showerror("Erreur", "Vous n'êtes pas connecté.")
            return

        content = self.input_field.get("1.0", tk.END).strip()

        if not content:
            return

        if content.startswith("/"):
            self._handle_command(content)
            self.input_field.delete("1.0", tk.END)
            return

        if self.current_private_recipient:
            self._send_json(
                {
                    "type": "private",
                    "recipient": self.current_private_recipient,
                    "content": content,
                }
            )

            self.input_field.delete("1.0", tk.END)
            return

        if content.startswith("@"):
            parts = content.split(" ", 1)

            if len(parts) >= 2:
                recipient = parts[0][1:]

                if recipient:
                    self._send_json(
                        {
                            "type": "private",
                            "recipient": recipient,
                            "content": parts[1],
                        }
                    )

                    self.input_field.delete("1.0", tk.END)
                    return

        self._send_json(
            {
                "type": "public",
                "content": content,
            }
        )
        self.input_field.delete("1.0", tk.END)

    def _send_json(self, data: dict):
        try:
            self._send_encrypted_json(data)
        except Exception as e:
            self._display_message(f"Erreur d'envoi: {e}", "system")

    def _handle_command(self, command: str):
        raw = command.strip()
        cmd = raw.lower()

        if cmd == "/aide":
            self._display_message(
                "📋 Commandes disponibles:\n"
                "  /aide - Afficher cette aide\n"
                "  /users - Voir les utilisateurs en ligne\n"
                "  /history - Afficher l'historique public\n"
                "  /history @nom [limite] - Afficher l'historique privé\n"
                "  /clear - Effacer le chat\n"
                "  /private @nom - Passer en mode privé avec un utilisateur\n"
                "  /cancel - Annuler le mode privé\n"
                "  @nom message - Envoyer un message privé\n"
                "  Cliquez sur un utilisateur dans la liste pour lui envoyer un message privé",
                "system",
            )

        elif cmd == "/users":
            self._send_json({"type": "get_users"})

        elif cmd.startswith("/history"):
            parts = raw.split()
            limit = 50

            if len(parts) >= 3 and parts[2].isdigit():
                limit = max(1, min(int(parts[2]), 100))

            if len(parts) >= 2:
                target = parts[1].strip()
                if target.startswith("@"):
                    target = target[1:]

                if not target:
                    self._display_message("⚠ Utilisation: /history @nom_utilisateur [limite]", "system")
                    return

                self._send_json({"type": "get_history", "target": target, "limit": limit})
            else:
                self._send_json({"type": "get_history", "target": "public", "limit": limit})

        elif cmd == "/clear":
            self.message_display.config(state=tk.NORMAL)
            self.message_display.delete("1.0", tk.END)
            self.message_display.config(state=tk.DISABLED)
            self._last_displayed_date = None

        elif cmd.startswith("/private"):
            parts = raw.split(" ", 1)

            if len(parts) >= 2:
                recipient = parts[1].strip()

                if recipient.startswith("@"):
                    recipient = recipient[1:]

                if recipient:
                    self._start_private_mode(recipient)
                else:
                    self._display_message("⚠ Utilisation: /private @nom_utilisateur", "system")
            else:
                self._display_message("⚠ Utilisation: /private @nom_utilisateur", "system")

        elif cmd == "/cancel":
            self._cancel_private_mode()

        else:
            self._display_message(f"⚠ Commande inconnue: {raw}", "system")

    def _start_private_mode(self, recipient: str):
        if recipient == self.username:
            self._display_message("⚠ Vous ne pouvez pas vous envoyer un message à vous-même", "system")
            return

        if recipient not in self.online_users:
            self._display_message(f"⚠ L'utilisateur {recipient} n'est pas en ligne", "system")
            return

        self.current_private_recipient = recipient
        self.private_indicator.config(text=f"🔒 Privé avec {recipient}")
        self.cancel_private_button.pack(side=tk.RIGHT, padx=5)
        self.input_field.focus()
        self.input_field.config(bg="#2a2a1a")

        self._display_message(
            f"🔒 Mode privé activé avec {recipient}. Tous vos messages lui seront envoyés en privé.",
            "system",
        )

    def _cancel_private_mode(self):
        if self.current_private_recipient:
            self._display_message(
                f"🔒 Mode privé avec {self.current_private_recipient} annulé",
                "system",
            )
            self.current_private_recipient = None
            self.private_indicator.config(text="")
            self.cancel_private_button.pack_forget()
            self.input_field.config(bg=self.COLORS["input_bg"])

    def _parse_timestamp(self, timestamp: str = None) -> datetime:
        if not timestamp:
            return datetime.now()

        try:
            return datetime.fromisoformat(timestamp)
        except Exception:
            try:
                return datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S")
            except Exception:
                return datetime.now()

    def _format_date_separator(self, dt: datetime) -> str:
        today = datetime.now().date()
        message_date = dt.date()

        if message_date == today:
            return "Aujourd'hui"

        if (today - message_date).days == 1:
            return "Hier"

        return dt.strftime("%d/%m/%Y")

    def _display_message(self, text: str, tag: str = "other", timestamp: str = None):
        self.message_display.config(state=tk.NORMAL)

        dt = self._parse_timestamp(timestamp)
        message_date = dt.date()
        time_str = dt.strftime("%H:%M")

        if self._last_displayed_date != message_date:
            separator = self._format_date_separator(dt)
            self.message_display.insert(tk.END, f"\n──── {separator} ────\n", "date_separator")
            self._last_displayed_date = message_date

        self.message_display.insert(tk.END, f"{time_str}  ", "timestamp")
        self.message_display.insert(tk.END, f"{text}\n", tag)

        self.message_display.see(tk.END)
        self.message_display.config(state=tk.DISABLED)

    def _update_status(self, connected: bool):
        if connected:
            self.status_dot.config(fg=self.COLORS["online"])
            self.status_label.config(text="Connecté")
        else:
            self.status_dot.config(fg=self.COLORS["offline"])
            self.status_label.config(text="Déconnecté")

    def _on_user_click(self, username: str):
        if username == self.username:
            self._display_message("ℹ C'est vous !", "system")
            return

        if messagebox.askyesno(
            "Message privé",
            f"Voulez-vous envoyer un message privé à {username} ?",
        ):
            self._start_private_mode(username)

    def _update_user_list(self, users: List[str]):
        self.online_users = users

        for widget in self.users_list_frame.winfo_children():
            widget.destroy()

        self.user_labels.clear()
        self.user_buttons.clear()

        other_users = sorted([u for u in users if u != self.username])
        all_users = [self.username] + other_users if self.username in users else other_users

        for user in all_users:
            user_frame = tk.Frame(
                self.users_list_frame,
                bg=self.COLORS["bg_medium"],
            )
            user_frame.pack(fill=tk.X, pady=1)

            if user == self.username:
                display_text = f"● {user} (vous)"
                fg_color = self.COLORS["online"]

                btn = tk.Label(
                    user_frame,
                    text=display_text,
                    bg=self.COLORS["bg_medium"],
                    fg=fg_color,
                    font=(self.font_family, 10, "bold"),
                    anchor="w",
                    padx=10,
                    pady=5,
                )
            else:
                display_text = f"● {user}"
                fg_color = self.COLORS["text_primary"]

                btn = tk.Button(
                    user_frame,
                    text=display_text,
                    bg=self.COLORS["bg_medium"],
                    fg=fg_color,
                    font=(self.font_family, 10),
                    anchor="w",
                    padx=10,
                    pady=5,
                    relief=tk.FLAT,
                    cursor="hand2",
                    command=lambda u=user: self._on_user_click(u),
                )

                def on_enter(e, b=btn, bg=self.COLORS["bg_light"]):
                    b.config(bg=bg)

                def on_leave(e, b=btn, bg=self.COLORS["bg_medium"]):
                    b.config(bg=bg)

                btn.bind("<Enter>", on_enter)
                btn.bind("<Leave>", on_leave)

            btn.pack(fill=tk.X)
            self.user_buttons[user] = btn

        self.users_title.config(text=f"👥 En ligne ({len(users)})")

    def _on_enter(self, event):
        if not event.state & 0x1:
            self._send_message()
            return "break"

        return None

    def _disconnect(self):
        if self.connected:
            self.connected = False
            self._update_status(False)

            try:
                if self.socket:
                    self.socket.close()
            except Exception:
                pass

    def _on_closing(self):
        self._disconnect()
        self.root.destroy()

    def _on_quit(self):
        self._disconnect()
        self.root.quit()
        self.root.destroy()


def main():
    try:
        ModernChatClient()
    except Exception as e:
        print(f"Erreur: {type(e).__name__}: {repr(e)}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
