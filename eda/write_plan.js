// 由 sip 生成：把叠层方案写入当前 PCB 工程
// 说明：本版本 EDA 仅开放「铜层数」写入口（PCB_Layer.setTheNumberOfCopperLayers），
// 介质厚度与 Dk 需在「设计 - 层管理器」按下方 stackup 参数手动填写。
const PLAN = {
  "stackup": "JLC04161H-7628",
  "layers": 4,
  "total_mm": 1.5976,
  "copper_mm": [
    0.04064,
    0.015239999999999998,
    0.015239999999999998,
    0.04064
  ],
  "gaps": [
    [
      {
        "t": 0.2104,
        "er": 4.4,
        "name": "7628"
      }
    ],
    [
      {
        "t": 1.065,
        "er": 4.6,
        "name": "core"
      }
    ],
    [
      {
        "t": 0.2104,
        "er": 4.4,
        "name": "7628"
      }
    ]
  ]
};

const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('sip', 600, r));

const before = await eda.pcb_Layer.getStackup();
const ok = await eda.pcb_Layer.setTheNumberOfCopperLayers(PLAN.layers);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('sip2', 1200, r));
const after = await eda.pcb_Layer.getStackup();

return {
  ok,
  plan: { stackup: PLAN.stackup, layers: PLAN.layers, total_mm: PLAN.total_mm },
  before: { layers: before.layers.length, total: before.totalThickness, unit: before.unit },
  after: { layers: after.layers.length, total: after.totalThickness, unit: after.unit },
  layersAfter: after.layers.map(l => ({ z: l.zIndex, name: l.layerName || l.name, type: l.type, t: l.thickness, er: l.er })),
};
