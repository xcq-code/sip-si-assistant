const comps = await eda.pcb_PrimitiveComponent.getAll();
const c = comps.find(x => (x.getState_Designator ? x.getState_Designator() : "") === "U1");
const pins = await c.getAllPins();
const p = pins[0];
let pad = null, keys = null;
try { pad = p.getState_Pad(); } catch (e) { pad = "ERR " + e; }
try { keys = Object.keys(pad); } catch (e) { keys = [String(pad)]; }
return { designator: c.getState_Designator(), pins: pins.length,
         padKeys: keys,
         padVals: keys.slice(0, 12).map(k => { try { return String(pad[k]); } catch (e) { return "?"; } }),
         type: typeof pad };
