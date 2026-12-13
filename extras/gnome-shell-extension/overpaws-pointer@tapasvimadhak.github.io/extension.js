// Overpaws cursor helper for GNOME Shell 45+ (Wayland).
// GNOME doesn't let normal apps read the pointer position, so this exports one tiny D-Bus method:
//   io.github.TapasviMadhak.Overpaws.Pointer.GetPointer() -> (x, y)   on the session bus.
import Gio from 'gi://Gio';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const NAME = 'io.github.TapasviMadhak.Overpaws.Pointer';
const PATH = '/io/github/TapasviMadhak/Overpaws/Pointer';
const IFACE = `<node>
  <interface name="${NAME}">
    <method name="GetPointer">
      <arg type="i" name="x" direction="out"/>
      <arg type="i" name="y" direction="out"/>
    </method>
  </interface>
</node>`;

export default class DesktopPetsPointer extends Extension {
    enable() {
        this._object = Gio.DBusExportedObject.wrapJSObject(IFACE, {
            GetPointer() {
                const [x, y] = global.get_pointer();
                return [x, y];
            },
        });
        this._object.export(Gio.DBus.session, PATH);
        this._owner = Gio.bus_own_name_on_connection(Gio.DBus.session, NAME, Gio.BusNameOwnerFlags.NONE, null, null);
    }

    disable() {
        if (this._owner) {
            Gio.bus_unown_name(this._owner);
            this._owner = 0;
        }
        this._object?.unexport();
        this._object = null;
    }
}
