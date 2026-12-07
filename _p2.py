p="提交材料.md"; s=open(p,encoding="utf-8").read()
table = open("out/vendor_verify.md", encoding="utf-8").read()
body = table.split("| 模型 |")[1].split("**兼容")[0]
body = "| 模型 |" + body + "**兼容 9/10**（唯一没通过的一家网关直接拒绝 `tools` 参数，不支持 function calling）"
s = s.replace("<!--VENDOR_TABLE-->", body)
s = s.replace("兼容 N/10", "兼容 9/10")
s = s.replace("文件：`out/sip_demo.mp4`（1280×720 / 24fps / H.264，约 2 分 20 秒）", "文件：`out/sip_demo_vo.mp4`（1280×720 / 24fps / H.264，1 分 39 秒，带中文旁白）")
open(p,"w",encoding="utf-8").write(s)
