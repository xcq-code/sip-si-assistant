const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('rd', 700, r));
const st = await eda.pcb_Layer.getStackup();
return {
  pcb: pcb.name,
  total: st.totalThickness,
  unit: st.unit,
  keys: Object.keys(st),
  layer0keys: st.layers.length ? Object.keys(st.layers[0]) : [],
  layers: st.layers,
};
