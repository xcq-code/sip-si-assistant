// 读指定 PCB 的叠层（默认 PCB1）
const want = (__CLI__.args && __CLI__.args.name) || 'PCB1';
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const target = pcbs.find(p => p.name === want) || pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(target.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('vp', 1000, r));

const st = await eda.pcb_Layer.getStackup();
const copper = (st.layers || []).filter(l => l.kind === 'copper');
const lines = await eda.pcb_PrimitiveLine.getAll();
const fills = await eda.pcb_PrimitiveFill.getAll();
return {
  pcb: target.name,
  copperCount: copper.length,
  copper: copper.map(l => ({ name: l.layerName, thick: l.thickness })),
  diel: (st.layers || []).filter(l => l.kind === 'dielectric').map(l => ({ t: l.thickness, er: l.permittivity })),
  total: st.totalThickness, unit: st.unit,
  lines: lines.length,
  fillLayers: [...new Set(fills.map(f => f.layer))],
};
