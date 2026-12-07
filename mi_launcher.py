"""
Mi Launcher - Minecraft + Fabric + conexión directa a servidor
Requisitos:  pip install customtkinter minecraft-launcher-lib pillow
Ejecutar:    python mi_launcher.py
"""
import json
import os
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import minecraft_launcher_lib as mll

try:
    from PIL import Image
except ImportError:
    Image = None

APP_DIR = Path.home() / ".mi_launcher"
CONFIG_FILE = APP_DIR / "config.json"
REDIRECT_URI = "https://login.live.com/oauth20_desktop.srf"
UA = {"User-Agent": "mi-launcher/1.0 (personal project)"}

DEFAULT_CONFIG = {
    "launcher_name": "Mi Launcher",
    "mc_version": "26.3",
    "game_dir": str(APP_DIR / "minecraft"),
    "ram_gb": 4,
    "theme_mode": "dark",          # dark | light | system
    "accent": "#3fa34d",
    "banner": "",
    "client_id": "",               # Azure Client ID para login Microsoft
    "account": {},                 # sesión guardada
    "servers": [{"name": "Mi servidor", "address": "play.ejemplo.com:25565"}],
    "selected_server": 0,
    "auto_join": True,
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except Exception:
        pass
    return cfg


def save_config(cfg):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def http_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


class Launcher(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        ctk.set_appearance_mode(self.cfg["theme_mode"])
        self.title(self.cfg["launcher_name"])
        self.geometry("900x620")
        self.minsize(820, 560)
        self.busy = False
        self.build_ui()

    # ------------------------------------------------------------------ UI
    def accent(self):
        return self.cfg["accent"]

    def build_ui(self):
        for w in self.winfo_children():
            w.destroy()
        self.title(self.cfg["launcher_name"])
        self.tabs = ctk.CTkTabview(self, segmented_button_selected_color=self.accent(),
                                   segmented_button_selected_hover_color=self.accent())
        self.tabs.pack(fill="both", expand=True, padx=12, pady=12)
        self.tab_play = self.tabs.add("Jugar")
        self.tab_mods = self.tabs.add("Mods")
        self.tab_set = self.tabs.add("Ajustes")
        self.build_play()
        self.build_mods()
        self.build_settings()

    def build_play(self):
        t = self.tab_play
        if self.cfg["banner"] and Image and os.path.exists(self.cfg["banner"]):
            try:
                img = Image.open(self.cfg["banner"])
                img.thumbnail((860, 200))
                self._banner = ctk.CTkImage(img, size=img.size)
                ctk.CTkLabel(t, image=self._banner, text="").pack(pady=(0, 10))
            except Exception:
                pass
        ctk.CTkLabel(t, text=self.cfg["launcher_name"], font=ctk.CTkFont(size=30, weight="bold")).pack(pady=(6, 2))
        ctk.CTkLabel(t, text=f"Minecraft {self.cfg['mc_version']}  •  Fabric").pack()

        # cuenta
        self.acc_label = ctk.CTkLabel(t, text=self.account_text())
        self.acc_label.pack(pady=(14, 4))
        ctk.CTkButton(t, text="Iniciar sesión con Microsoft", fg_color="transparent", border_width=1,
                      command=self.login_dialog).pack()

        # servidor
        row = ctk.CTkFrame(t, fg_color="transparent")
        row.pack(pady=16)
        ctk.CTkLabel(row, text="Servidor:").pack(side="left", padx=6)
        names = [s["name"] for s in self.cfg["servers"]] or ["(ninguno)"]
        idx = min(self.cfg["selected_server"], len(names) - 1)
        self.server_var = ctk.StringVar(value=names[idx])
        ctk.CTkOptionMenu(row, values=names, variable=self.server_var, fg_color=self.accent(),
                          button_color=self.accent(), command=self.on_server).pack(side="left")
        self.auto_var = ctk.BooleanVar(value=self.cfg["auto_join"])
        ctk.CTkCheckBox(t, text="Entrar automáticamente al servidor", variable=self.auto_var,
                        fg_color=self.accent(), command=self.on_auto).pack()

        self.play_btn = ctk.CTkButton(t, text="▶  JUGAR", height=60, width=300, font=ctk.CTkFont(size=22, weight="bold"),
                                      fg_color=self.accent(), hover_color=self.accent(), command=self.on_play)
        self.play_btn.pack(pady=22)
        self.status = ctk.CTkLabel(t, text="Listo")
        self.status.pack()
        self.progress = ctk.CTkProgressBar(t, width=420, progress_color=self.accent())
        self.progress.set(0)
        self.progress.pack(pady=8)

    def build_mods(self):
        t = self.tab_mods
        top = ctk.CTkFrame(t, fg_color="transparent")
        top.pack(fill="x", pady=4)
        self.mod_query = ctk.CTkEntry(top, placeholder_text="Buscar mods en Modrinth...", width=380)
        self.mod_query.pack(side="left", padx=4)
        self.mod_query.bind("<Return>", lambda e: self.search_mods())
        ctk.CTkButton(top, text="Buscar", width=80, fg_color=self.accent(), command=self.search_mods).pack(side="left", padx=4)
        ctk.CTkButton(top, text="Abrir carpeta mods", width=140, fg_color="transparent", border_width=1,
                      command=self.open_mods).pack(side="right", padx=4)
        ctk.CTkButton(top, text="Instalar Fabric API", width=140, fg_color="transparent", border_width=1,
                      command=lambda: self.install_mod_async("fabric-api")).pack(side="right", padx=4)
        self.mod_list = ctk.CTkScrollableFrame(t)
        self.mod_list.pack(fill="both", expand=True, pady=6)
        self.mod_status = ctk.CTkLabel(t, text="Los mods se descargan para tu versión y Fabric.")
        self.mod_status.pack()

    def build_settings(self):
        t = ctk.CTkScrollableFrame(self.tab_set)
        t.pack(fill="both", expand=True)
        self.e = {}

        def field(label, key, width=360):
            ctk.CTkLabel(t, text=label).pack(anchor="w", padx=10, pady=(10, 0))
            en = ctk.CTkEntry(t, width=width)
            en.insert(0, str(self.cfg[key]))
            en.pack(anchor="w", padx=10)
            self.e[key] = en

        field("Nombre del launcher", "launcher_name")
        field("Versión de Minecraft", "mc_version")
        field("RAM (GB)", "ram_gb", 100)
        field("Carpeta del juego", "game_dir", 520)
        field("Color de acento (hex, ej. #3fa34d)", "accent", 140)
        field("Azure Client ID (login Microsoft)", "client_id", 460)

        ctk.CTkLabel(t, text="Tema").pack(anchor="w", padx=10, pady=(10, 0))
        self.theme_var = ctk.StringVar(value=self.cfg["theme_mode"])
        ctk.CTkOptionMenu(t, values=["dark", "light", "system"], variable=self.theme_var).pack(anchor="w", padx=10)

        ctk.CTkLabel(t, text="Imagen de banner").pack(anchor="w", padx=10, pady=(10, 0))
        ctk.CTkButton(t, text="Elegir imagen...", width=160, command=self.pick_banner).pack(anchor="w", padx=10)

        ctk.CTkLabel(t, text="Servidores (uno por línea: Nombre | direccion:puerto)").pack(anchor="w", padx=10, pady=(14, 0))
        self.srv_box = ctk.CTkTextbox(t, height=110, width=520)
        self.srv_box.insert("1.0", "\n".join(f"{s['name']} | {s['address']}" for s in self.cfg["servers"]))
        self.srv_box.pack(anchor="w", padx=10)

        ctk.CTkButton(t, text="Guardar ajustes", fg_color=self.accent(), command=self.save_settings).pack(anchor="w", padx=10, pady=18)

    # ------------------------------------------------------------ handlers
    def account_text(self):
        a = self.cfg.get("account") or {}
        return f"Sesión: {a['name']}" if a.get("name") else "Sin sesión iniciada"

    def on_server(self, name):
        names = [s["name"] for s in self.cfg["servers"]]
        if name in names:
            self.cfg["selected_server"] = names.index(name)
            save_config(self.cfg)

    def on_auto(self):
        self.cfg["auto_join"] = self.auto_var.get()
        save_config(self.cfg)

    def pick_banner(self):
        p = filedialog.askopenfilename(filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp")])
        if p:
            self.cfg["banner"] = p

    def save_settings(self):
        try:
            self.cfg["launcher_name"] = self.e["launcher_name"].get().strip() or "Mi Launcher"
            self.cfg["mc_version"] = self.e["mc_version"].get().strip()
            self.cfg["ram_gb"] = max(1, int(self.e["ram_gb"].get()))
            self.cfg["game_dir"] = self.e["game_dir"].get().strip()
            self.cfg["accent"] = self.e["accent"].get().strip()
            self.cfg["client_id"] = self.e["client_id"].get().strip()
            self.cfg["theme_mode"] = self.theme_var.get()
            servers = []
            for line in self.srv_box.get("1.0", "end").splitlines():
                if "|" in line:
                    n, a = [x.strip() for x in line.split("|", 1)]
                    if n and a:
                        servers.append({"name": n, "address": a})
            self.cfg["servers"] = servers
            self.cfg["selected_server"] = 0
        except ValueError:
            messagebox.showerror("Error", "La RAM debe ser un número entero.")
            return
        save_config(self.cfg)
        ctk.set_appearance_mode(self.cfg["theme_mode"])
        self.build_ui()
        self.tabs.set("Ajustes")

    def set_status(self, text, progress=None):
        self.after(0, lambda: self.status.configure(text=text))
        if progress is not None:
            self.after(0, lambda: self.progress.set(progress))

    # --------------------------------------------------------------- login
    def login_dialog(self):
        cid = self.cfg.get("client_id", "").strip()
        if not cid:
            messagebox.showinfo(
                "Falta Client ID",
                "Para iniciar sesión necesitas un Azure Client ID (gratis):\n"
                "1) portal.azure.com > Microsoft Entra ID > Registros de aplicaciones > Nuevo\n"
                "2) Cuentas personales de Microsoft, y Redirect URI (Cliente público):\n"
                f"   {REDIRECT_URI}\n"
                "3) Copia el 'Application (client) ID' en Ajustes.")
            return
        url, state, verifier = mll.microsoft_account.get_secure_login_data(cid, REDIRECT_URI)
        webbrowser.open(url)
        dlg = ctk.CTkInputDialog(
            text="Inicia sesión en el navegador y pega aquí la URL final\n(la página queda en blanco, es normal):",
            title="Login Microsoft")
        result = dlg.get_input()
        if not result:
            return
        try:
            code = mll.microsoft_account.parse_auth_code_url(result.strip(), state)
            acc = mll.microsoft_account.complete_login(cid, None, REDIRECT_URI, code, verifier)
            self.cfg["account"] = acc
            save_config(self.cfg)
            self.acc_label.configure(text=self.account_text())
        except Exception as ex:
            messagebox.showerror("Login falló", str(ex))

    def get_session(self):
        acc = self.cfg.get("account") or {}
        if not acc.get("name"):
            raise RuntimeError("Inicia sesión con tu cuenta de Microsoft primero.")
        try:  # renovar token
            acc = mll.microsoft_account.complete_refresh(
                self.cfg["client_id"], None, REDIRECT_URI, acc["refresh_token"])
            self.cfg["account"] = acc
            save_config(self.cfg)
        except Exception:
            pass
        return acc

    # ----------------------------------------------------------------- play
    def on_play(self):
        if self.busy:
            return
        self.busy = True
        self.play_btn.configure(state="disabled")
        threading.Thread(target=self.play_worker, daemon=True).start()

    def find_fabric_id(self, gdir):
        mv = self.cfg["mc_version"]
        for v in mll.utils.get_installed_versions(gdir):
            if v["id"].startswith("fabric-loader-") and v["id"].endswith("-" + mv):
                return v["id"]
        return None

    def play_worker(self):
        try:
            acc = self.get_session()
            gdir = self.cfg["game_dir"]
            Path(gdir, "mods").mkdir(parents=True, exist_ok=True)
            mv = self.cfg["mc_version"]

            vid = self.find_fabric_id(gdir)
            if not vid:
                self.set_status(f"Instalando Minecraft {mv} + Fabric...", 0)
                state = {"max": 1}
                cb = {
                    "setStatus": lambda s: self.set_status(s),
                    "setMax": lambda m: state.update(max=max(m, 1)),
                    "setProgress": lambda p: self.after(0, lambda: self.progress.set(p / state["max"])),
                }
                mll.fabric.install_fabric(mv, gdir, callback=cb)
                vid = self.find_fabric_id(gdir)
                if not vid:
                    raise RuntimeError("No se encontró la versión de Fabric instalada.")

            self.set_status("Preparando lanzamiento...", 1)
            options = {
                "username": acc["name"],
                "uuid": acc["id"],
                "token": acc["access_token"],
                "jvmArguments": [f"-Xmx{self.cfg['ram_gb']}G", f"-Xms{min(2, self.cfg['ram_gb'])}G"],
            }
            cmd = mll.command.get_minecraft_command(vid, gdir, options)
            if self.cfg["auto_join"] and self.cfg["servers"]:
                srv = self.cfg["servers"][min(self.cfg["selected_server"], len(self.cfg["servers"]) - 1)]
                cmd += ["--quickPlayMultiplayer", srv["address"]]
            self.set_status("Minecraft iniciado. ¡A jugar!", 1)
            subprocess.Popen(cmd, cwd=gdir)
        except Exception as ex:
            self.after(0, lambda: messagebox.showerror("Error", str(ex)))
            self.set_status("Error")
        finally:
            self.busy = False
            self.after(0, lambda: self.play_btn.configure(state="normal"))

    # ----------------------------------------------------------------- mods
    def open_mods(self):
        p = Path(self.cfg["game_dir"], "mods")
        p.mkdir(parents=True, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(p)  # type: ignore
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)])

    def search_mods(self):
        q = self.mod_query.get().strip()
        self.mod_status.configure(text="Buscando...")
        threading.Thread(target=self.search_worker, args=(q,), daemon=True).start()

    def search_worker(self, q):
        try:
            facets = json.dumps([["project_type:mod"], ["categories:fabric"],
                                 [f"versions:{self.cfg['mc_version']}"]])
            url = ("https://api.modrinth.com/v2/search?limit=20&facets="
                   + urllib.parse.quote(facets) + "&query=" + urllib.parse.quote(q))
            hits = http_json(url)["hits"]
            self.after(0, lambda: self.show_hits(hits))
        except Exception as ex:
            self.after(0, lambda: self.mod_status.configure(text=f"Error: {ex}"))

    def show_hits(self, hits):
        for w in self.mod_list.winfo_children():
            w.destroy()
        for h in hits:
            row = ctk.CTkFrame(self.mod_list)
            row.pack(fill="x", pady=3, padx=2)
            ctk.CTkLabel(row, text=h["title"], font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=8, pady=(4, 0))
            ctk.CTkLabel(row, text=h["description"][:110], text_color="gray").pack(anchor="w", padx=8)
            ctk.CTkButton(row, text="Instalar", width=80, fg_color=self.accent(),
                          command=lambda pid=h["project_id"]: self.install_mod_async(pid)).place(relx=1.0, x=-10, rely=0.5, anchor="e")
        self.mod_status.configure(text=f"{len(hits)} resultados para {self.cfg['mc_version']}")

    def install_mod_async(self, project, _seen=None):
        threading.Thread(target=self.install_mod, args=(project, set()), daemon=True).start()

    def install_mod(self, project, seen):
        if project in seen:
            return
        seen.add(project)
        try:
            qs = urllib.parse.urlencode({
                "loaders": json.dumps(["fabric"]),
                "game_versions": json.dumps([self.cfg["mc_version"]]),
            })
            versions = http_json(f"https://api.modrinth.com/v2/project/{project}/version?{qs}")
            if not versions:
                self.after(0, lambda: self.mod_status.configure(text=f"'{project}' no tiene versión para {self.cfg['mc_version']}"))
                return
            v = versions[0]
            f = next((x for x in v["files"] if x.get("primary")), v["files"][0])
            dest = Path(self.cfg["game_dir"], "mods")
            dest.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(f["url"], headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                (dest / f["filename"]).write_bytes(r.read())
            self.after(0, lambda: self.mod_status.configure(text=f"Instalado: {f['filename']}"))
            for d in v.get("dependencies", []):
                if d.get("dependency_type") == "required" and d.get("project_id"):
                    self.install_mod(d["project_id"], seen)
        except Exception as ex:
            self.after(0, lambda: self.mod_status.configure(text=f"Error instalando: {ex}"))


if __name__ == "__main__":
    Launcher().mainloop()
