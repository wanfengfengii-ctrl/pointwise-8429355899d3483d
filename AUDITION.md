# 制作单的逐词试听

工坊为一份当前章稿开试听。甲、乙是稿里的两个词。甲有原录 A1 和替录 A2，乙有原录 B1 和替录 B2。录次都已实收。A1 和 A2 可以有相同样件字节，仍是两个原号。操作者按录次原号交接。

## 试听接口

依 README 的 JSON HTTP 调用约定使用 `POST /audition`。词位从 0 开始。`open` 的 `take_ids` 按全章词序提交，数组长度等于词数。每个录次须出自同章同稿对应词位的 `[position, position+1)` 领读。换录使用相同的来源条件。

| `action` | 其余请求字段 | 成功响应 |
| --- | --- | --- |
| `open` | `chapter_id`, `revision_id`, `take_ids` | 201，`audition_id` 和 `policy` |
| `replace` | `audition_id`, `position`, `take_id` | 200，`audition_id`、`position`、`take_id` |
| `hear` | `audition_id`, `position`, `request_id` | 200，`audition_id`、`position`、`take_id`、`sample`、`receipt_id` |
| `approve` | `audition_id` | 200，`audition_id` |
| `abandon` | `audition_id` | 200，`audition_id` |

`policy` 为 `hold` 或 `replace`，所有试听单采用同一口径。`hold` 保留已试听词位上的录次，换成其他原号返回 409。`replace` 允许换成其他原号，每次实际换录后该位须重新取样，其余词位的依据继续有效。听审员可继续取未试听位，配音员可继续换未试听位。取样与换录争同一位时，按实际受理先后判断。

`request_id` 为试听单内的非空字符串。`sample` 是首次该请求所取原录次的 Base64 样件，`receipt_id` 为正整数。同号同位返回首次响应，重开、换录和结束后均可复领。原号改位返回 409。复领不补听。同一选片在该位未变的期间若取得多张试听执，交卷沿用其中最早的一张。欠听时交卷返回 409，`missing_positions` 列出尚欠的词位，按词序排列。成功交卷固定每一位的实际录次及其试听原执。交卷或放弃后，首次听取及换录返回 409，仍可复领先前成功响应。

请求格式或词位非法返回 400，未知业务原号返回 404，已知录次与指定章稿或词位不符、章稿已过期或办理状态冲突返回 409。被拒办理保持原有业务结果。

## 签发

`POST /publish` 的试听请求传 `chapter_id`、`revision_id` 和 `audition_id`，普通请求仍传 `take_ids`。试用仅凭已经成功交卷、对应同章同稿的试听单签发当前稿，成功为 201。欠听、放弃、已知错配或稿次已过期返回 409，不生成正式单。试听交卷与普通录次核准分别办理，试听交卷不会把替录加入普通 `/available` 候选。

试听制作单沿用普通制作单的外层字段。`lines` 按词序逐位列出 `line_number`、`range`、`take_id`、原领读 `source` 和 `audition_receipt_id`。用 `POST /history` 传 `sheet_id` 可读回同一份签发内容。普通制作单的行仍使用原有 `approval_id`。

## 请求演练

先以 A1、B1 开单，取甲词，再将乙词换为 B2。此时交卷只欠词位 1。实际取到 B2 后可交卷签出 A1、B2，签发行中的两条试听执可分别按各自原请求复领。

另开一单，先取 A1、B1，再将甲词换为同字节的 A2。采用 `hold` 时换录返回 409，可按 A1、B1 交卷。采用 `replace` 时换录成功，交卷只欠词位 0。复领旧请求仍返回 A1 且仍欠词位 0，新请求取到 A2 后可按 A2、B1 交卷。若先换 A2 再首次取甲词，则两种口径均返回 A2。

`python3 -B audition_exercise.py fixture` 用原接口准备这组录次，核对普通签发和历史。`python3 -B audition_exercise.py feature` 在试听功能就绪后执行换录、交卷、签发和同库重开的请求演练。任一业务断言失败均非零退出。

`.pointwise-runtime.json` 登记环回 API 启动和 `/ready` 就绪查询。现有 `verify` 跑普通回归，`demo` 演示原工坊的签发与重开。也可用 `python3 -B serve_workshop.py --host 127.0.0.1 --port 8765` 启动服务。README 中的原工坊命令继续可用。
