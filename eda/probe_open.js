const a = __CLI__.args || {};
const r = {};
try { r.open = await eda.dmt_Project.openProject(a.uuid); } catch (e) { r.openErr = String(e); }
await new Promise(x => eda.sys_Timer.setTimeoutTimer("t", 8000, x));
try { r.cur = await eda.dmt_Project.getCurrentProjectUuid(); } catch (e) { r.curErr = String(e); }
try { r.pcbs = await eda.dmt_Pcb.getAllPcbsInfo(); } catch (e) { r.pcbsErr = String(e); }
return r;
