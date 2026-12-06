import os
import threading

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from sync import WebDavClient, SyncManager

try:
    from android.storage import primary_external_storage_path
    DEFAULT_STORAGE = primary_external_storage_path()
except ImportError:
    DEFAULT_STORAGE = os.path.expanduser("~")


class DirPickerPopup(Popup):
    """Simple directory browser. on_select receives the chosen directory."""

    def __init__(self, title, start_path, list_dirs, on_select, **kwargs):
        super().__init__(title=title, size_hint=(0.95, 0.9), **kwargs)
        self.current = start_path
        self.list_dirs = list_dirs
        self.on_select = on_select
        layout = BoxLayout(orientation="vertical", padding=10, spacing=8)
        self.path_label = Label(text=self.current, size_hint_y=None, height=30)
        scroll = ScrollView()
        self.list_box = BoxLayout(orientation="vertical", spacing=4,
                                  size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroll.add_widget(self.list_box)
        btns = BoxLayout(size_hint_y=None, height=48, spacing=8)
        up = Button(text="..")
        up.bind(on_press=self.go_up)
        choose = Button(text="Diesen Ordner wählen")
        choose.bind(on_press=self.choose)
        cancel = Button(text="Abbrechen")
        cancel.bind(on_press=self.dismiss)
        btns.add_widget(up)
        btns.add_widget(choose)
        btns.add_widget(cancel)
        layout.add_widget(self.path_label)
        layout.add_widget(scroll)
        layout.add_widget(btns)
        self.content = layout
        self.refresh()

    def refresh(self):
        self.path_label.text = self.current
        self.list_box.clear_widgets()
        try:
            dirs = sorted(self.list_dirs(self.current))
        except Exception as exc:
            dirs = []
            self.path_label.text = f"{self.current}  (Fehler: {exc})"
        for d in dirs:
            btn = Button(text=d, size_hint_y=None, height=44)
            btn.bind(on_press=lambda _, name=d: self.enter(name))
            self.list_box.add_widget(btn)

    def enter(self, name):
        self.current = os.path.join(self.current, name)
        self.refresh()

    def go_up(self, *_):
        parent = os.path.dirname(self.current.rstrip(os.sep))
        if parent and parent != self.current:
            self.current = parent
            self.refresh()

    def choose(self, *_):
        self.on_select(self.current)
        self.dismiss()


def list_local_dirs(path):
    return [d for d in os.listdir(path)
            if os.path.isdir(os.path.join(path, d)) and not d.startswith(".")]


class SyncLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", padding=10, spacing=10, **kwargs)
        self.server = TextInput(hint_text="https://cloud.example.com", multiline=False)
        self.user = TextInput(hint_text="Benutzername", multiline=False)
        self.password = TextInput(hint_text="App-Passwort", multiline=False, password=True)
        self.pairs_box = BoxLayout(orientation="vertical", spacing=6, size_hint_y=None)
        self.pairs_box.bind(minimum_height=self.pairs_box.setter("height"))
        pairs_scroll = ScrollView(size_hint_y=1)
        pairs_scroll.add_widget(self.pairs_box)
        add_btn = Button(text="Sync-Paar hinzufügen", size_hint_y=None, height=44)
        add_btn.bind(on_press=self.add_pair)
        self.sync_btn = Button(text="Alle synchronisieren", size_hint_y=None, height=48)
        self.sync_btn.bind(on_press=self.run_sync)
        self.log = Label(text="Bereit.", size_hint_y=None, height=220,
                         halign="left", valign="top")
        self.log.bind(size=self.log.setter("text_size"))
        log_scroll = ScrollView(size_hint_y=None, height=220)
        log_scroll.add_widget(self.log)
        for w in (self.server, self.user, self.password, pairs_scroll,
                  add_btn, self.sync_btn, log_scroll):
            self.add_widget(w)
        self.app = App.get_running_app()
        self.manager = SyncManager(
            dav_factory=self._dav_factory,
            state_dir=os.path.join(self.app.user_data_dir, "state"),
            pairs_file=os.path.join(self.app.user_data_dir, "pairs.json"),
        )
        self.refresh_pairs()

    def _dav_factory(self, remote_dir):
        return WebDavClient(self.server.text, self.user.text,
                            self.password.text, remote_dir)

    def refresh_pairs(self):
        self.pairs_box.clear_widgets()
        for pair in self.manager.load_pairs():
            row = BoxLayout(size_hint_y=None, height=40, spacing=6)
            row.add_widget(Label(text=f"{pair.local_dir}  →  /{pair.remote_dir}"))
            rm = Button(text="Entfernen", size_hint_x=None, width=100)
            rm.bind(on_press=lambda _, p=pair: self.remove_pair(p))
            row.add_widget(rm)
            self.pairs_box.add_widget(row)
        if not self.manager.load_pairs():
            self.pairs_box.add_widget(Label(text="Noch keine Sync-Paare.",
                                           size_hint_y=None, height=40))

    def remove_pair(self, pair):
        pairs = [p for p in self.manager.load_pairs() if p.id != pair.id]
        self.manager.save_pairs(pairs)
        self.refresh_pairs()

    def add_pair(self, *_):
        DirPickerPopup(
            "Lokalen Ordner wählen", DEFAULT_STORAGE, list_local_dirs,
            on_select=self.after_local_chosen,
        ).open()

    def after_local_chosen(self, local_dir):
        try:
            dav = self._dav_factory("")
            remote_dirs = [i.path for i in dav.list_dir("") if i.is_dir]
        except Exception as exc:
            self.append_log(f"Fehler bei Remote-Liste: {exc}")
            return

        def list_remote_dirs(path):
            return [i.path.rsplit("/", 1)[-1] for i in dav.list_dir(path) if i.is_dir]

        DirPickerPopup(
            "Remote-Ordner in Nextcloud wählen", "",
            lambda p: list_remote_dirs(p),
            on_select=lambda remote: self.save_new_pair(local_dir, remote),
        ).open()

    def save_new_pair(self, local_dir, remote_dir):
        from sync import SyncPair
        pairs = self.manager.load_pairs()
        pairs.append(SyncPair.new(local_dir, remote_dir))
        self.manager.save_pairs(pairs)
        self.refresh_pairs()

    def append_log(self, msg):
        self.log.text += f"\n{msg}"

    def run_sync(self, *_):
        self.sync_btn.disabled = True
        self.append_log("Synchronisiere ...")
        threading.Thread(target=self._sync_worker, daemon=True).start()

    def _sync_worker(self):
        try:
            for pair in self.manager.load_pairs():
                report = self.manager.sync_pair(pair)
                self.append_log(
                    f"{pair.local_dir} → /{pair.remote_dir}: "
                    f"hochgeladen {len(report.uploaded)}, heruntergeladen "
                    f"{len(report.downloaded)}, remote gelöscht "
                    f"{len(report.deleted_remote)}, lokal gelöscht "
                    f"{len(report.deleted_local)}, Konflikte {len(report.conflicts)}"
                )
        except Exception as exc:
            self.append_log(f"Fehler: {exc}")
        finally:
            self.sync_btn.disabled = False


class CloudSyncApp(App):
    def build(self):
        return SyncLayout()


if __name__ == "__main__":
    CloudSyncApp().run()
