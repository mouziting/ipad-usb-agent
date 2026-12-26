# iPad USB Agent

Control a USB-connected iPad from Windows through a local MCP server or an Edge tab. The browser console exposes native controls, on-demand screenshots and a JSON batch runner. The UI and the [batch reference](BATCH.md) are in Chinese.

**V0.2 · 实验版**　已在 Windows 11 x64、Python 3.14、iPad14,10 和 iPadOS 27.4 上验证核心流程。其他型号和系统版本尚未验证。iPhone 暂未适配。

## 两种使用方式

- 本地 Codex 通过 MCP 读取控件、操作应用、获取截图或执行批次。
- 能操作本机 Edge 标签页的浏览器 Agent 可以直接使用网页。填入 JSON 后，电脑会在本地连续执行，浏览器只需查看进度和结果。普通云端对话无法单凭一个本机网址访问设备。

底层使用 [iphone-cli](https://github.com/HyunSeob/iphone-cli) 的 Apple 无障碍和输入服务。项目增加了 Windows 适配、控件引用、批次调度、画面对照、Web 控制台与 MCP 工具。该路径无需 WDA 或开发者签名应用。

## 安装

1. 安装 Windows 版 Apple 设备、64 位 Python 3.14 和 Edge。只连接一台自有 iPad，解锁并在设备上信任这台电脑。开启开发者模式并按系统提示重启确认。
2. 在仓库根目录打开 PowerShell。安装器会在 work 下创建虚拟环境，安装 Python 依赖，从上游下载并校验 Windows 版 iph，最后绑定唯一已配对的 USB iPad。
3. 执行以下命令。若首次启动读取失败，保持解锁并点网页上的「重连」。完整诊断可能切换到系统设置。

~~~powershell
python setup_windows.py
.\app\Open-iPad.cmd
~~~

若已安装依赖但首次设备识别失败，重新连接后运行 `python setup_windows.py --bind`。更换设备前先停止服务，再删除本机 work/target.txt 并重新绑定。

## 浏览器操作

打开 [控件模式](http://127.0.0.1:18736/) 或 [Agent 执行](http://127.0.0.1:18736/batch)。第一次请运行 [只读示例](example.json)，它会读取界面并检查是否有按钮。没有按钮时断言会失败。也可通过命令行运行。

~~~powershell
.\work\v\Scripts\python.exe app\ipad_batch.py example.json
~~~

- 点击一行会真实操作设备。查看详情请先启用「点行查属性」。同名按钮按区域和临时编号区分。
- 需要确认控件遗漏时打开「画面模式」。默认手动截图。坐标手势仅校准了 3180 × 2384、2 倍缩放、landscapeLeft 的测试配置。其他设备请优先使用控件。
- 多步操作参阅 [批量指令](BATCH.md)。遇到超时先检查实际结果，避免重复写入。停止无法撤回已经发出的动作。
- 先停止运行中的批次，再运行 `app\Stop-iPad-Web.cmd`。如需停止 USB 守护进程，运行 `work\v\Scripts\python.exe app\ipad.py stop`。

## 本地 MCP

将以下内容合并到 Codex 的 config.toml，并将两个路径改成实际绝对路径。新会话先调用 ipad_status，再使用 ipad_step 或 ipad_batch。

~~~toml
[mcp_servers.ipad_usb]
command = 'C:\Projects\ipad-usb-agent\work\v\Scripts\python.exe'
args = ['C:\Projects\ipad-usb-agent\app\ipad_mcp.py']
~~~

## 安全与限制

仅在可信电脑上运行，控制台绑定 127.0.0.1:18736。不要做端口转发，也不要把 work、设备标识、日志、截图或配对文件提交到仓库。浏览器扩展和远程 Agent 可能看到设备内容。授权前确认作用范围，避免在页面或录制草稿中输入敏感信息。

实测提醒事项的优先级、备注或子任务可能使整行标题从原始无障碍树中消失。未命中时请用截图确认。单次点击可能耗时数秒，坐标输入更慢。批处理减少浏览器交互次数，无法保证实时操作。

## License

[MIT + NO CLAUDE (MITNC-1.0)](LICENSE) applies to this project's own code and documentation. This is a source-available project with an exclusion for Anthropic and other parties defined in Section 2. It is not OSI open source. External software retains its own licenses. See [third-party notices](THIRD_PARTY_NOTICES.md).
