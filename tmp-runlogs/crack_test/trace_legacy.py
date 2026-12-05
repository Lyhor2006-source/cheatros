import time
import frida

dev = frida.get_usb_device()
sess = dev.attach(23592)
print("Attached to 23592!")

js = """
const mod = Process.getModuleByName("client");
console.log("client base: " + mod.base);
const fns = {
    is_outlaw_device: 0x104af70,
    anti_cheat_check: 0x104cd74,
    mobile_acsdk_check: 0x104d4bc,
    inspect_loaded_modules: 0x104d64c,
    check_graphic_states: 0x104d6e0,
};
for (const [name, off] of Object.entries(fns)) {
    Interceptor.attach(mod.base.add(off), {
        onEnter() { console.log("[CALL] " + name); },
        onLeave(retval) { console.log("[RET] " + name + " -> " + retval); },
    });
}
"""
script = sess.create_script(js)
script.load()
print("Hooks loaded, watching for 5s...")
time.sleep(5)
sess.detach()
