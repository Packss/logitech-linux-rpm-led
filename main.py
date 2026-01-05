import sys
import gi
import socket
import threading
from dataclasses import dataclass
from typing import Callable
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, Gio, GObject, GLib, Gdk

from games.forza_horizon import ForzaHorizon5
from games.f12019 import F12019
from games.f12023 import F12023
from games.dirt_rally_2_0 import DirtRally2
from games.automobilista_2 import Automobilista2
from games.beamng_drive import BeamNGDrive
from wheels.g29 import G29


@dataclass(frozen=True)
class GameEntry:
    name: str
    image_path: str
    factory: Callable[[], object]


class Widget(Gtk.Box):
    __gtype_name__ = 'Widget'

    def __init__(self, name, image_path):
        super().__init__()
        self._name = name

        # Create an image widget
        self._image = image_path

    @GObject.Property
    def name(self):
        return self._name

    @GObject.Property
    def image(self):
        return self._image


class WheelRPMWindow(Gtk.ApplicationWindow):
    def __init__(self, *args, **kwargs):
        # Create the main window
        super().__init__(*args, **kwargs)

        self.thread = None
        self.stop_event = threading.Event()
        self.running = False

        self.set_title("G29 RPM LED indicator")
        self.set_default_size(250, 100)
        # Favor floating behavior on tiling WMs (best-effort, may be ignored depending on compositor/WM).
        self._configure_floating_mode()
        # Create a box to organize the elements
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        inner_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

        title = Gtk.Label()
        title.set_text("Select your game:")
        box.append(title)
        box.append(inner_box)
        self.set_child(box)

        # Create factory
        factory_widget = Gtk.SignalListItemFactory()
        factory_widget.connect("setup", self._on_factory_widget_setup)
        factory_widget.connect("bind", self._on_factory_widget_bind)

        # Create a dropdown (Gtk.ComboBoxText)
        self.model_widget = Gio.ListStore(item_type=Widget)

        self.games = [
            GameEntry(name="Forza Horizon 5", image_path='icons/forza-horizon-5.png', factory=ForzaHorizon5),
            GameEntry(name="F1 2019", image_path='icons/f1-2019.png', factory=F12019),
            GameEntry(name="F1 2023", image_path='icons/f1-2023.png', factory=F12023),
            GameEntry(name="Dirt Rally 2.0", image_path='icons/dirt-rally-2-0.png', factory=DirtRally2),
            GameEntry(name="AMS 2 / pCars / pCars2", image_path='icons/ams-2.png', factory=Automobilista2),
            GameEntry(name="BeamNG.drive", image_path='icons/ams-2.png', factory=BeamNGDrive),
        ]

        for game_entry in self.games:
            self.model_widget.append(Widget(name=game_entry.name, image_path=game_entry.image_path))
        combo = Gtk.DropDown(model=self.model_widget, factory=factory_widget)
        inner_box.append(combo)

        self.wheel = G29()
        connected = self.wheel.connect()

        self.wheel_check = Gtk.CheckButton()
        self.wheel_check.set_sensitive(False)
        self.wheel_check.set_label("Wheel detected?")
        self.wheel_check.set_active(bool(connected))

        # Create a button (Gtk.Button)
        button = Gtk.Button(label="Start")
        button.connect("clicked", self.on_button_clicked, combo)
        inner_box.append(button)
        box.append(self.wheel_check)

        # Keep wheel status fresh (supports hot-plug + auto-reconnect feedback)
        GLib.timeout_add(500, self._refresh_wheel_status)

    def _configure_floating_mode(self):
        # Many tiling WMs float dialogs/utility windows; GTK support differs across backends.
        # Use safe feature-detection to avoid crashes on GTK4/Wayland.
        try:
            self.set_resizable(False)
        except Exception:
            pass

        for method_name, value in (
            ("set_keep_above", True),
            ("set_skip_taskbar_hint", True),
            ("set_skip_pager_hint", True),
        ):
            method = getattr(self, method_name, None)
            if callable(method):
                try:
                    method(value)
                except Exception:
                    pass

        set_type_hint = getattr(self, "set_type_hint", None)
        if callable(set_type_hint):
            try:
                set_type_hint(Gdk.WindowTypeHint.UTILITY)
            except Exception:
                try:
                    set_type_hint(Gdk.WindowTypeHint.DIALOG)
                except Exception:
                    pass

    def on_button_clicked(self, button, combo):
        choice = combo.get_selected()
        game = self.games[choice].factory()

        if not self.running:
            self.running = True
            self.stop_event.clear()
            self.thread = threading.Thread(target=self.game_handling_loop, args=(game, self.wheel, self.stop_event), daemon=True)
            self.thread.start()
            button.set_label("Stop")
        else:
            self.stop_event.set()
            button.set_sensitive(False)
            GLib.timeout_add(100, self._wait_thread_stop, button)
            self.running = False
            button.set_label("Start")

    def game_handling_loop(self, game, wheel, stop_event: threading.Event):
        udp_socket = game.connect()
        try:
            udp_socket.settimeout(0.5)
        except Exception:
            pass
        percent = 0

        while not stop_event.is_set():
            try:
                data = game.read_data(udp_socket=udp_socket)
            except socket.timeout:
                continue
            except OSError:
                break

            percent = game.get_rpm_percent(data, percent)
            wheel.leds_rpm(percent if percent != 0 else 0)

        # ensure LEDs off on exit
        wheel.leds_rpm(0)
        try:
            udp_socket.close()
        except Exception:
            pass

    def _refresh_wheel_status(self):
        # Attempt reconnect opportunistically and update UI indicator.
        connected = self.wheel.maybe_reconnect()
        self.wheel_check.set_active(bool(connected))
        return True

    def _wait_thread_stop(self, button):
        if self.thread is not None and self.thread.is_alive():
            return True
        button.set_sensitive(True)
        return False

    def _on_factory_widget_setup(self, factory, list_item):
        box = Gtk.Box(spacing=6, orientation=Gtk.Orientation.HORIZONTAL)
        label = Gtk.Label()
        image = Gtk.Image()
        box.append(image)
        box.append(label)
        list_item.set_child(box)

    def _on_factory_widget_bind(self, factory, list_item):
        box = list_item.get_child()
        image = box.get_first_child()
        label = image.get_next_sibling()
        widget = list_item.get_item()
        image.set_from_file(widget.image)
        label.set_text(widget.name)


class RpmWheelApp(Adw.Application):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.connect('activate', self.on_activate)

    def on_activate(self, app):
        self.win = WheelRPMWindow(application=app)
        self.win.connect('destroy', self.quit)
        self.win.present()


if __name__ == "__main__":
    app = RpmWheelApp(application_id="com.example.GtkApplication")
    app.run(sys.argv)
