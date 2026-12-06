# 槐安社区摄影讲评室

值班员登记原作、展样、可用线索和前轮辨认。主持人发行匿名卷，现场讲评员在与出卷端断开后办理盲评、普通讲评和补证续办。结课员领取固定讲评册，逐条追到正式接收的原卷。

## 运行

需要 Python 3.11，使用标准库。把命令从项目根目录运行。

```sh
python3 -B check_project.py
python3 -B demo.py
```

`check_project.py` 由运行平台提供，原套件也可用 `python3 -B -m unittest discover -s tests` 执行。演示使用两个临时 SQLite 文件、两个本地 HTTP 服务、有限样片和手算断言。接收后关闭出卷服务，完成讲评、补证与编册，再重开现场读回首执和固定册。

手动启动时为两端选不同数据库文件。

```sh
python3 -B -m issue.http --db issue.sqlite --port 8011
python3 -B -m intake.http --db site.sqlite --port 8012
```

默认绑定 `127.0.0.1`，用途是可信的本地讲评工作间。`seed.json` 提供课程参考原件及 `evening` 轮次。初始化重新打开已有数据库时补齐缺失结构和种子记录，保留同标识的现场存量值。业务写请求各用一次 SQLite 写事务，读取采用一致的本地事务视图。样例在 `demo.py`，传输、数据库和测试所用临时文件均独立于其他项目。

## JSON HTTP 入口

请求和响应使用 UTF-8 JSON。编号、匿名号和来源号接受 ASCII 字母、数字、点、下划线及连字符，首字符为字母或数字。讲评员姓名及原评语可使用 Unicode。成功业务响应为 200，包括无首执的资格终态。输入有误返回 400，未知对象返回 404，编号、证据或状态冲突返回 409。错误对象有 `error` 与 `detail`。下表括号内列出 JSON 字段。

| 出卷端 | 输入及返回 |
| --- | --- |
| `POST /originals` | `original_id`, `label`, `content`。按独立编号登记并返回原件。相同内容可以属于多个原件。 |
| `GET /originals/{id}` | 返回对应原件。 |
| `POST /samples` | `sample_id`, `original_id`。已登记原件可关联独立展样，返回展样及归属。 |
| `GET /samples/{id}` | 返回展样及原件号。 |
| `POST /disclosures` | `disclosure_id`, `authorized`, `rule`。登记需授权的来源线索。规则用实际展样号。 |
| `POST /recognitions` | `round_id`, `reviewer`，以及 `source` 或 `sample_id` 中的一项。按原件身份记录前轮辨认。 |
| `GET /recognitions/{round_id}` | 返回 `round_id` 和按姓名、来源排序的 `recognitions`，每项有 `reviewer`, `source`。这是单独交付现场的完整轮次快照。空数组表示该轮无人登记辨认。 |
| `POST /packets` | `packet_id`, `round_id`, `previous_round_id`, `samples`, `sources` 与可选 `disclosures`。`samples` 是按卷内顺序排列的 `{alias,sample_id}` 数组，`sources` 列出公开允许的原件号，`disclosures` 是授权线索编号数组。成功返回 `packet` 字符串及发行 `receipt`。 |
| `GET /packets/{packet_id}` | 按原号补发同样的 `packet` 和发行 `receipt`。同号重发走此入口。 |

| 现场端 | 输入及返回 |
| --- | --- |
| `POST /recognition-snapshots` | 输入出卷端完整快照。首次固定该前轮事实，同一事实集合可精确重送。已安装轮次的事实集合变动报冲突。 |
| `POST /receive` | `{packet}`。校验后保存正式原字节，返回实收信息。完全相同的原件重投返回同一 `received_id`，同号异件报冲突。 |
| `GET /received/{received_id}` | 返回实收号、卷号、轮次、样片匿名号、摘要、固定原件、有效 `supplements` 和当前 `explanations`。 |
| `POST /supplements` | `{packet_id,rule}`。规则的成员使用该卷匿名号。有效补证返回实收号及该卷已生效规则，重复规则返回现状。矛盾规则报冲突，所有已生效证据保留。 |
| `POST /reviews` | `request_id`, `received_id`, `reviewer`, `aliases`, `mode`, `comment`。选一张或两张不同样片，类别为 `blind` 或 `ordinary`。返回 `request_id`, `status`, `receipt`。 |
| `GET /reviews/{request_id}` | 返回已成立的原首执或当前待定记录。未知号和资格拒绝号返回 404。 |
| `POST /rounds` / `GET /rounds/{round_id}` | 登记或查询轮次上下文，字段为 `round_id`, `title`。 |
| `POST /close` | `{round_id}`。为已知轮次签发固定册，重复结课返回该册。 |
| `GET /books/{book_id}` | 返回固定册及逐项原出处。 |

## 出卷、裁决和结课口径

来源规则格式为 `{"members":["X","Y"],"source":"P","minimum":1,"maximum":1}`。含义是列出的成员里恰有一张来自 P。上下限是含端点的整数，允许从零到成员总数。发行线索使用登记的展样号，现场补证使用实收卷匿名号。未知引用、越界计数和空成员数组报错。省略发行线索表示采用公开来源范围内独立的对应。多个样片可同源，是否成立取决于全部生效规则。

发行前枚举全部公开一致的来源对应，并检查私人底稿落在其中。正式卷携带每个合法的全卷对应，顺序按匿名号位置和按字典序列出的来源确定。私人底稿的实际对应只保存在出卷端，原件内容及内部展样号留在目录。V1 外层包含 `version`, `kind`, `body`, `digest`，`kind` 为 `photo-review`。序列化按键名排序、紧凑分隔并采用 ASCII JSON 转义，`digest` 是规范正文的 SHA-256 完整性摘要。正文用 `evidence.sources` 和 `evidence.worlds` 表示公开解释。已确定来源的 V1 旧件也可收取，其正文用 `evidence.known` 给出唯一全卷对应。摘要用于发现字节和正文错误。收件使用可信的正式卷交接流程。

盲评用实收卷标明的前轮快照。讲评员从已安装快照里读取其此前认出的原件集合。对每个合法解释，同时核对所选样片是否全部未被认出。通过数等于总数时 `accepted` 并发放首执，零时 `rejected`，其余为 `pending`，后两种的 `receipt` 为 `null`。补证对整卷共同解释求交，空集报冲突。缺少前轮快照时盲评报冲突。普通讲评由讲评员显式选择，核验实收选择后办理。

同一请求号绑定实收号、讲评员、按输入顺序的样片选择、类别和原评语。待定记录在原参数重试时重新核对本卷的最新有效证据。正式重投、已拒绝的同参重投各返回原结局，改参报冲突。只有首次正式受理才分配 `accepted_sequence` 和首执。结课从当时正式首执收集条目，按该序号排序，交叉核验原实收号、卷号和匿名引用，并保留原卷摘要。待定件不入册。此后可继续办理待定请求，已签发的册按原号读取签发时的固定条目。

## 日常样例

1. 登记内容相同的原作 P、Q 及各自展样。把讲评员林辨认过的两张 P 展样归为一条前轮事实。
2. 发行一张已知来自 Q 的样片、一个恰有一张来自 P 的双样复评卷以及一个独立来源的对照卷。
3. 现场安装辨认快照并实收各卷，关闭出卷服务。
4. 提交单张普通讲评，生成第一份正式首执。
5. 在复评卷分别盲评 X、Y、X+Y，依次得到待定、待定、拒绝。独立对照的整对待定。
6. 对复评卷补证 X 来自 P，拒绝后来的矛盾补证，保持独立卷原状。
7. 同参重试 X 和 Y，分别得到拒绝与受理。重复普通讲评领取原首执。
8. 结课册按普通讲评、Y 的盲评排列并记录各自原卷。重开现场后按原号读取册及两份首执。
