# Agent 0.2 指令格式

在「Agent 执行」粘贴单个 JSON 对象。检查只校验语法、字段和展开数量，不操作设备。执行会先完整校验。网页、CLI、ipad_batch 共享同一台设备、服务和批次锁。

### 需预先创建同名测试列表 · 在测试列表区分两个“更多”

```json
{
  "app":"com.apple.reminders",
  "steps":[
    {"action":"assert","name":"Codex Agent V0.2 测试"},
    {"action":"tap","name":"更多","role":"button","region":"left"},
    {"action":"wait_for","name":"编辑列表"},
    {"action":"tap","name":"关闭关联菜单"},
    {"action":"wait_for","name":"Codex Agent V0.2 测试"},
    {"action":"tap","name":"更多","role":"button","region":"main"},
    {"action":"wait_for","name":"选择提醒事项"},
    {"action":"tap","name":"关闭关联菜单"},
    {"action":"assert","name":"Codex Agent V0.2 测试"},
    {"action":"assert","name":"添加分区"}
  ],
  "return":"compact"
}
```

### 循环、分支和跳过

```json
{"app":"com.apple.reminders","for_each":["05 滚动","06 同名","07 检查"],"steps":[
 {"action":"assert","name":"Codex Agent V0.2 测试"},
 {"if":{"contains":"${item}","region":"main"},
  "then":[{"action":"find","contains":"${item}","region":"main"},{"action":"assert","target":"$result"}],
  "else":[{"action":"screenshot","size":960}]}
]}
```

- steps 必填。可选 app 限制前台 bundle，每步检查，跨应用时省略。max_seconds 默认 900，上限 1800。for_each 1–50 个字符串，按字面替换 ${item}。展开最多 300 步，含分支和被跳过步骤。return 可选 compact 或 full，后者展开日志。请求体上限 96 KiB。
- 任意动作可加 skip_if 或 if_present，值为一个定位对象。if 为存在判断，then 必填，else 可选。可重试的是读取条件，不能自动重试写入。暂停、停止在检查点生效，已发到设备的动作无法撤销。每个提交有唯一请求号，服务内保留最近 512 个，最近 8 批可查询。重启清空。另点一次执行属于新请求。
- 控件定位字段可直接写在动作里，或放入 target 对象，两者互斥。name、role、value 精确，contains 或 text 在名称和值中查找，regex 匹配同一文本，state 如 selected、focused、disabled。region 用 left、main 或逻辑点矩形 [左,上,右,下]。左右按屏宽 21% 粗分。parent 匹配直接父 e 编号。多个字段取交集，操作要求唯一。target 字符串表示名称、e 编号或本轮最近一次 find 的 $result。
- ref 绑定提交时的会话和树版本。例 {"action":"tap","ref":"e32"}，请换成页面当前值。批内界面刷新后尝试重定位，跨应用、身份冲突或超过最近 40 次读取时会停止。不要在保存的流程里写临时编号。控件页「开始录制」→ 手动操作 →「转为指令」，复查后保存。草稿存于当前浏览器本地，可能包含输入内容。

| 动作 | 参数和注意事项 |
|---|---|
| find、assert、wait_for、wait_gone | find 要求唯一，assert 只要求存在。等待默认 8 秒，timeout_ms 100–60000，显式 retries 0–4。单次设备调用可能超过时间。连续判断复用最新树，要求强制重读时插入 snapshot。 |
| tap、select | 控件定位。select 需先进入应用选择模式，已选跳过，操作后检查 selected。tap 也可用 points。 |
| double_tap、long_press | 控件中心或 points 两数。 |
| drag、swipe | points 四数，起点及终点。 |
| scroll | 用控件定位指定滚动锚点，direction 为 up 或 down。 |
| scroll_until、collect | 指定查找条件，可设 anchor 定位对象、direction、max_scrolls 1–12。collect 以角色、名称、值、标识及父名称去重，完全同名可能合并。restore:true 尝试反向回滚，日志 at_start 表示是否复原。虚拟列表先重新 find 再操作。 |
| type、replace、clear | 当前唯一聚焦的可编辑框。前两项需要 text，最多 1500 字符。clear 使用全选及退格。部分应用不暴露焦点。 |
| key | key 为 return、backspace、esc、tab、cmd+a、space、up、down、left、right。效果取决于应用。 |
| home、open_app | 回主屏幕或用 bundle 启动应用。 |
| snapshot、screenshot | 前者 full:true 读原始属性。后者 size 最长边 640/960/1280/1590/2384/3180，quality 30–95，crop 用逻辑点矩形。日志最多保留最后 5 张，点击查看。 |

坐标 unit 用 pt（默认 1590×1192）、px（3180×2384）或 %（0 到小于 100）。坐标均基于全屏，点裁剪图会自动换算。先在画面模式取得基准，或在批内加 screenshot。真实操作后基准失效，下个坐标动作需新截图。图像变化检查无法识别所有微小变化，请优先用控件。坐标只校准了iPad14,10 的 landscapeLeft。

### 本地 Codex

新会话用 ipad_batch(command="submit", plan=...)，再用 command="poll", job=返回编号。另有 validate、current、pause、resume、stop。使用引用时传上次 session 和 summary.rev。CLI 在项目目录执行以下命令。

```powershell
work\v\Scripts\python.exe app\ipad_batch.py example.json --validate
work\v\Scripts\python.exe app\ipad_batch.py example.json
```

CLI 可加 --start 2，或 --command poll --job 批次号。CLI 以语义定位为主。只在确认现场后续跑。网页优先，云端 Agent 无需调用这些接口。

