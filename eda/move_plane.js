// 把 GND 平面从底层挪到 L2（Inner1），保留同样的开槽
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const target = pcbs.find(p => p.name === 'PCB1') || pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(target.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('mv', 900, r));

const old = await eda.pcb_PrimitiveFill.getAll();
const oldBottom = old.filter(f => f.layer === 2);

async function fill(x, y, w, h, net, layer) {
  const poly = eda.pcb_MathPolygon.createPolygon(['R', x, y, w, h, 0, 0]);
  const pl = await eda.pcb_PrimitivePolyline.create(net, layer, poly, 0, false);
  const f = await pl.convertToFill();
  return f && (f.primitiveId || f.id);
}

const i1 = await fill(100, -1500, 950, 1200, 'GND', 15);
const i2 = await fill(1250, -1500, 1150, 1200, 'GND', 15);

if (oldBottom.length) await eda.pcb_PrimitiveFill.delete(oldBottom.map(f => f.primitiveId));
if (eda.pcb_Document && eda.pcb_Document.save) await eda.pcb_Document.save();
await new Promise(r => eda.sys_Timer.setTimeoutTimer('mv2', 1200, r));

const fills = await eda.pcb_PrimitiveFill.getAll();
return {
  created: [i1, i2],
  deleted: oldBottom.length,
  fills: fills.map(f => ({ id: f.primitiveId, layer: f.layer, net: f.net, src: (f.complexPolygon || f.polygon).getSource() })),
};
