const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('probe', 800, r));

const out = {};
try {
  const lines = await eda.pcb_PrimitiveLine.getAll();
  out.lines = { count: lines.length, keys: lines.length ? Object.keys(lines[0]) : [] };
  if (lines.length) out.line0 = lines[0];
} catch (e) { out.lines = 'ERR ' + e.message; }

try {
  const vias = await eda.pcb_PrimitiveVia.getAll();
  out.vias = { count: vias.length, keys: vias.length ? Object.keys(vias[0]) : [] };
  if (vias.length) out.via0 = vias[0];
} catch (e) { out.vias = 'ERR ' + e.message; }

try {
  const pours = await eda.pcb_PrimitivePour.getAll();
  out.pours = { count: pours.length, keys: pours.length ? Object.keys(pours[0]) : [] };
  if (pours.length) out.pour0 = pours[0];
} catch (e) { out.pours = 'ERR ' + e.message; }

return out;
