// 新建一块空 PCB 作为 4 层模板的载体
const proj = await eda.dmt_Project.getCurrentProjectInfo();
const uuid = await eda.dmt_Pcb.createPcb();
await eda.dmt_Project.waitForReady(proj.uuid, 60000);
const info = uuid ? await eda.dmt_Pcb.getPcbInfo(uuid) : null;
const all = await eda.dmt_Pcb.getAllPcbsInfo();
return { projectUuid: proj.uuid, created: uuid, info, pcbs: all.map(p => ({ uuid: p.uuid, name: p.name })) };
