import os
import threading

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from sync import WebDavClient, StateStore, SyncEngine

try:
    from android.storage import primary_external_storage_path
    DEFAULT_LOCAL = os.path.join(primary_external_storage_path(), "cloud_sync")
except ImportError:
    DEFAULT_LOCAL = os.path.join(os.path.expanduser("~"), "cloud_sync")


class SyncLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", padding=10, spacing=10, **kwargs)
        self.server = TextInput(hint_text="https://cloud.example.com", multiline=False)
        self.user = TextInput(hint_text="Benutzername", multiline=False)
        self.password = TextInput(hint_text="App-Passwort", multiline=False, password=True)
        self.local = TextInput(text=DEFAULT_LOCAL, multiline=False)
        self.log = Label(text="Bereit.", size_hint_y=None, height=300,
                         halign="left", valign="top")
        self.log.bind(size=self.log.setter("text_size"))
        scroll = ScrollView()
        scroll.add_widget(self.log)
        self.btn = Button(text="Synchronisieren", size_hint_y=None, height=48)
        self.btn.bind(on_press=self.run_sync)
        for w in (self.server, self.user, self.password, self.local, scroll, self.btn):
            self.add_widget(w)

    def append_log(self, msg):
        self.log.text += f"\n{msg}"

    def run_sync(self, *_):
        self.btn.disabled = True
        self.append_log("Synchronisiere ...")
        threading.Thread(target=self._sync_worker, daemon=True).start()

    def _sync_worker(self):
        try:
            os.makedirs(self.local.text, exist_ok=True)
            state = StateStore(os.path.join(App.get_running_app().user_data_dir, "state.db"))
            dav = WebDavClient(self.server.text, self.user.text, self.password.text)
            report = SyncEngine(dav, state, self.local.text).sync()
            state.close()
            self.append_log(
                f"Hochgeladen: {len(report.uploaded)}, "
                f"heruntergeladen: {len(report.downloaded)}, "
                f"remote gelöscht: {len(report.deleted_remote)}, "
                f"lokal gelöscht: {len(report.deleted_local)}, "
                f"Konflikte: {len(report.conflicts)}"
            )
            for p in report.conflicts:
                self.append_log(f"Konflikt (beide Versionen behalten): {p}")
        except Exception as exc:
            self.append_log(f"Fehler: {exc}")
        finally:
            self.btn.disabled = False


class CloudSyncApp(App):
    def build(self):
        return SyncLayout()


if __name__ == "__main__":
    CloudSyncApp().run()
