// 打开指定工程，导出其最“重”的那块 PCB 的几何
const arg = __CLI__.args || {};
const projUuid = arg.projectUuid;
const outPath = arg.out;

let step = 'open';
let opened = null;
try {
  opened = await eda.dmt_Project.openProject(projUuid);
  step = 'wait';
  await eda.dmt_Project.waitForReady(projUuid, 120000).catch(() => false);
  await new Promise(r => eda.sys_Timer.setTimeoutTimer('pj', 2500, r));

  step = 'pcbs';
  const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  const isCopper = (id) => id === 1 || id === 2 || (id >= 15 && id <= 46);

  const summary = [];
  let best = null;

  for (const p of pcbs) {
    step = 'doc:' + p.name;
    const tabId = await eda.dmt_EditorControl.openDocument(p.uuid);
    await eda.dmt_EditorControl.waitForDocumentReady(tabId, 180000).catch(() => false);
    await new Promise(r => eda.sys_Timer.setTimeoutTimer('doc' + p.name, 1200, r));
    const lines = (await eda.pcb_PrimitiveLine.getAll()).filter(l => isCopper(l.layer));
    const st = await eda.pcb_Layer.getStackup().catch(() => null);
    const copper = st && st.layers ? st.layers.filter(l => l.kind === 'copper').length : 0;
    summary.push({ name: p.name, uuid: p.uuid, lines: lines.length, copper });
    if (!best || lines.length > best.lines.length) best = { ...p, lines, st, copper };
  }

  if (!best) return { ok: false, step, pcbs: summary, msg: 'no pcb' };

  step = 'export';
  const vias = await eda.pcb_PrimitiveVia.getAll();
  const fills = (await eda.pcb_PrimitiveFill.getAll()).filter(f => isCopper(f.layer));
  const pours = (await eda.pcb_PrimitivePour.getAll()).filter(f => isCopper(f.layer));
  const polySource = (f) => {
    const p = f.complexPolygon || f.polygon;
    try { return p && p.getSource ? p.getSource() : null; } catch (e) { return null; }
  };

  const data = {
    pcb: best.name,
    unit: best.st.unit,
    stackup: best.st,
    tracks: best.lines.filter(l => (l.net || '').length > 0).map(l => ({
      net: l.net, layer: l.layer, x1: l.startX, y1: l.startY, x2: l.endX, y2: l.endY, w: l.lineWidth,
    })),
    vias: vias.map(v => ({ net: v.net, x: v.x, y: v.y, d: v.diameter, hole: v.holeDiameter })),
    fills: fills.map(f => ({ net: f.net, layer: f.layer, kind: 'fill', poly: polySource(f) })),
    pours: pours.map(f => ({ net: f.net, layer: f.layer, kind: 'pour', poly: polySource(f) })),
  };

  await eda.sys_FileSystem.saveFileToFileSystem(outPath, new Blob([JSON.stringify(data)], { type: 'application/json' }));

  return {
    ok: true, step,
    pcb: best.name,
    tracks: data.tracks.length, vias: data.vias.length,
    fills: data.fills.length, pours: data.pours.length,
    copper: best.copper,
    pcbs: summary,
    out: outPath,
  };
} catch (e) {
  return { ok: false, step, err: String(e && e.message || e) };
}
