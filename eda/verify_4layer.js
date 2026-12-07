// 验证 PCB3 是否成了 4 层
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const target = pcbs.find(p => p.name === 'PCB3') || pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(target.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('v4', 1200, r));

const st = await eda.pcb_Layer.getStackup();
const copper = (st.layers || []).filter(l => l.kind === 'copper');
const diel = (st.layers || []).filter(l => l.kind === 'dielectric');
return {
  pcb: target.name,
  copperCount: copper.length,
  copper: copper.map(l => ({ name: l.layerName, thick: l.thickness })),
  diel: diel.map(l => ({ name: l.layerName, t: l.thickness, er: l.permittivity, mat: l.material })),
  total: st.totalThickness, unit: st.unit,
};
