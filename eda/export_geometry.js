// 导出板级几何：走线 + 过孔 + 参考面铜区 + 真实叠层
const out = (__CLI__.args && __CLI__.args.out) || 'C:/Users/admin/Doubao/chats/2026-12-05/new-chat/stackup-planner/out/board_geometry.json';

const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('geo', 900, r));

const isCopper = (id) => id === 1 || id === 2 || (id >= 15 && id <= 46);

const lines = (await eda.pcb_PrimitiveLine.getAll())
  .filter(l => isCopper(l.layer) && (l.net || '').length > 0);
const vias = await eda.pcb_PrimitiveVia.getAll();
const st = await eda.pcb_Layer.getStackup();

const fills = (await eda.pcb_PrimitiveFill.getAll()).filter(f => isCopper(f.layer));
const pours = (await eda.pcb_PrimitivePour.getAll()).filter(f => isCopper(f.layer));

function polySource(f) {
  const p = f.complexPolygon || f.polygon;
  try { return p && p.getSource ? p.getSource() : null; } catch (e) { return null; }
}

const data = {
  pcb: pcb.name,
  unit: st.unit,
  stackup: st,
  tracks: lines.map(l => ({
    net: l.net, layer: l.layer,
    x1: l.startX, y1: l.startY, x2: l.endX, y2: l.endY,
    w: l.lineWidth,
  })),
  vias: vias.map(v => ({ net: v.net, x: v.x, y: v.y, d: v.diameter, hole: v.holeDiameter })),
  fills: fills.map(f => ({ net: f.net, layer: f.layer, kind: 'fill', poly: polySource(f) })),
  pours: pours.map(f => ({ net: f.net, layer: f.layer, kind: 'pour', poly: polySource(f) })),
};

await eda.sys_FileSystem.saveFileToFileSystem(out, new Blob([JSON.stringify(data)], { type: 'application/json' }));

const nets = {};
for (const t of data.tracks) nets[t.net] = (nets[t.net] || 0) + 1;
return {
  pcb: data.pcb, out,
  tracks: data.tracks.length, vias: data.vias.length,
  fills: data.fills.length, pours: data.pours.length,
  nets: Object.keys(nets).length,
  widths: [...new Set(data.tracks.map(t => t.w))].sort((a, b) => a - b),
  layers: [...new Set(data.tracks.map(t => t.layer))],
  fillPolys: data.fills.map(f => f.poly),
};
