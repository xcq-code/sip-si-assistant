// 检查构造成果并保存
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('p9', 700, r));

const fills = await eda.pcb_PrimitiveFill.getAll();
const lines = await eda.pcb_PrimitiveLine.getAll();

let saveResult = null;
try {
  if (typeof eda.pcb_Document !== 'undefined' && typeof eda.pcb_Document.save === 'function') {
    saveResult = await eda.pcb_Document.save();
  } else {
    saveResult = 'no pcb_Document.save; keys=' + (typeof eda.pcb_Document !== 'undefined' ? Object.keys(eda.pcb_Document).join(',') : 'undefined');
  }
} catch (e) { saveResult = 'ERR:' + e.message; }

return {
  fills: fills.map(f => ({ id: f.primitiveId, net: f.net, layer: f.layer, src: (f.complexPolygon || f.polygon).getSource() })),
  lineCount: lines.length,
  targetLines: lines.filter(l => (l.net === 'OUT' || l.net === 'VCC')).map(l => ({ net: l.net, layer: l.layer, x1: l.startX, y1: l.startY, x2: l.endX, y2: l.endY, w: l.lineWidth })),
  saveResult,
};
