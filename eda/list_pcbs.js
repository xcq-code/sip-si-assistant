const proj = await eda.dmt_Project.getCurrentProjectInfo();
let pcbs = null, err = null;
try { pcbs = await eda.dmt_Pcb.getAllPcbsInfo(); } catch (e) { err = String(e && e.message || e); }
return {
  project: proj && { name: proj.name, uuid: proj.uuid },
  pcbCount: pcbs ? pcbs.length : null,
  pcbs: pcbs ? pcbs.map(p => ({ name: p.name, uuid: p.uuid })) : null,
  err,
};
