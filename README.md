# 社区无障碍读物录音工坊

社区图书馆编辑交来一章分词稿。领班按定稿划段，配音员领取并交录音样件，听审员按原号试听和核准。编辑重排或补词后，制作员按当前稿重新查可用录音，补齐缺段再签发。制作人员按单中顺序取样，值班人员可在服务重开后按原单号复查。

## 运行

需要 Python 3.11 标准库。在项目根目录运行以下命令。

```sh
python3 -B check_project.py
python3 -B -m production.workshop demo
python3 -B -m production.workshop init
python3 -B -m production.workshop serve --port 8765
```

`check_project.py` 由平台在物化时提供，执行 `tests` 中的完整回归。也可直接运行 `python3 -B -m unittest discover -s tests -t .`。`demo` 用独立临时库和本机 HTTP 跑通领读、实收、听审、签旧单、改稿、缺录补录、签新单和重开。`init` 与 `serve` 默认使用 `.runtime/workshop.sqlite3`。可在子命令前加 `--db 路径`。初始化返回 `seed_run_id`。重复执行保留样例章的修改、原稿、本地录音和已签发单。

## JSON HTTP

服务监听 `127.0.0.1`。各入口用 `POST`、`Content-Type: application/json` 和 UTF-8 JSON 对象，请求体上限为 1 MiB。章号和配音员名字须有非空文字。章号以原字符串区分。稿号和业务原号均使用响应中的正整数。

| 路径 | 输入字段 | 成功结果 |
| --- | --- | --- |
| `/chapter_import` | `chapter_id`, `words` | 201，初稿及有序词数组 |
| `/edit` | `chapter_id`, `base_revision_id`, `action` 和动作字段 | 201，新稿及基准父稿号 |
| `/current` | `chapter_id` | 200，当前稿 |
| `/revision` | `chapter_id`, `revision_id` | 200，指定稿 |
| `/open_run` | `chapter_id`, `revision_id` | 201，固定稿的 `run_id` |
| `/plan_segments` | `run_id`, `ranges` | 201，追加后的计划段，相同区间重复添加只保留一份 |
| `/run_coverage` | `run_id` | 200，`planned`、已领并集 `claimed`、未领 `unclaimed` |
| `/claim` | `run_id`, `revision_id`, `start`, `end`, `reader` | 201，`claim_id`、章稿、区间、领读词和配音员 |
| `/get_claim` | `claim_id` | 200，固定领读单 |
| `/record` | `claim_id`, `sample` | 201，`take_id`、领读出处及上一实收录次原号 |
| `/get_take` | `take_id` | 200，实收样件、领读出处、上一录次及同单备选原号 |
| `/review_take` | `take_id`, `verdict` | 201，`review_id`、录次、原范围和结论 |
| `/get_review` | `review_id` | 200，原听审记录 |
| `/available` | `chapter_id`, `revision_id` | 200，指定稿和按词位排列的 `takes` 候选 |
| `/publish` | `chapter_id`, `revision_id`, `take_ids` | 201，`sheet_id`、章稿、完整稿面及章序冻结行 |
| `/history` | `sheet_id` | 200，签发时的完整制作单 |

第一次初始化导入 `garden-read`，原词面为 `前言 / 请 / 向 / 左 / 请 / 向 / 左`，计划区间为 `[0,4)` 和 `[4,7)`。以下请求读取当前稿，随后可使用真实响应中的稿号和初始化输出中的班次号领取。

```sh
curl -sS -H 'Content-Type: application/json' -d '{"chapter_id":"garden-read"}' http://127.0.0.1:8765/current
```

## 词位、录次与签发

词数组按原顺序保存。导入与插入接受非空数组，各词为非空字符串。区间统一使用零起算的半开整数词位。`move` 与 `copy` 需要 `start`、`end`、`at`；`delete` 需要 `start`、`end`；`insert` 需要 `at`、`words`。`at` 采用基准稿词间边界，可取稿尾。移动落在原段内或两端时保持词序，仍提交新稿。移动保持词的出处，复制和插入产生新词，删除只移去所选词。班次固定到明确稿号，领读须落在一个已划区间内，重叠领读允许。班次覆盖以计划域内实际领取为准。

`sample` 为可解码且结果非空的 Base64 字符串，可使用 `samples/take.b64`。同单重复交样件产生独立原号。`verdict` 接受 `approved` 或 `declined`。同一录次多次通过时，候选引用最早通过号。只有原词仍全部存在，并以原顺序连续出现时，才为指定稿返回 `range`、`take_id`、`approval_id` 和 `source`。原词断开后恢复连续，原核准可恢复适用。删除原词再写同文，后续稿仍缺该原词。

签发以当前稿为准，逐项计算实际适用段。每词恰覆盖一次才生成制作单。相接的段各自保留出处，重复选择会产生重叠。零词稿用空选片签发零明细。失败响应包含 `error` 和 `message`。不合法的词位、样件和请求用 400，原号未知或稿号错章用 404，重复章、过期基准、过期签发及领读班次稿不符用 409。选片未满足签发条件用 422 `incomplete`，同批返回 `missing`、`overlaps`、`unavailable`，无正式单号。已知无效录次附源章、稿、领读单和源区间，未知录次返回提交的原号。已签发单保存目标稿、稿面和每行适用段、录音、核准与原出处。

`chapter` 持有章稿及原词，`sessions` 管理班次和领读，`takes` 保存实收录次，`review` 评估目标稿资格，`production` 核对覆盖并保存制作单。改稿端和签发端分别使用单个 SQLite 写事务，HTTP 查询读取一致快照。固定样件、有序稿和整数词位使相同请求序列的业务结果可重查。
