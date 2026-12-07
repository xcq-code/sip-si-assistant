p="README.md"; s=open(p,encoding="utf-8").read()
s=s.replace('''结果见 [`out/vendor_verify.md`](out/vendor_verify.md)，每条模型实际执行的命令都在里面。结论是朴素的一条：**能调工具的模型都能拿到同一组数**——这也是这个工具存在的意义，判断不该来自模型的记忆。''','''结果：**10 个模型里 9 个兼容**（唯一没通过的那家网关拒绝了 `tools` 参数，即不支持 function calling）。记录见 [`out/vendor_verify.md`](out/vendor_verify.md)，每家实际执行的命令都在里面。结论是朴素的一条：**能调工具的模型都能拿到同一组数**——这也是这个工具存在的意义，判断不该来自模型的记忆。''')
open(p,"w",encoding="utf-8").write(s)
