# 制版带与物理票凭单

## 输入与坐标

原始字节文件头固定为 `PP1` 加 LF。`I<格号>,<字元数>:<字样><LF>` 描述一个格；`Z<格数><LF>` 封带。计数十进制无前导零。格数范围 1–32，字样长度 1–64 个 Unicode 标量，允许未归一化的组合字符、LF 和任意合法标点。逐字元读取后才消费一枚 LF 终结符，封带后不允许其他字节。登记的格号可乱序到达，最终集合严格为 1 至封带格数。UTF-8 验证不依赖片段大小。端点为从 0 开始的左闭右开字节区间。

SHA-256 核对收到的原带。输入带上限为 16384 字节。数据错误产生业务错误，数据库不发布半份版次。已有版号只能重放同一份带。

## 台面接口

CLI `--db PATH` 放在命令之前。`ingest <edition> <file> --chunk 1` 接受文件或 `-`。HTTP `POST /tape/{id}` 使用 `application/octet-stream`，长度由 Content-Length 给出。其他台面命令 GET 与 POST 采用 `/bench/<command>[/<id>…]`。命令列表可通过 `GET /routes` 取得。POST 请求使用 `application/json`。

| 操作 | 主要字段或提交次序 |
|---|---|
| `edition`、`cell`、`locate` | 版号、格号，或原带字节位置 |
| `gallery`、`records` | 版号，返回格序 CSV 凭单或原带记录 |
| `compose-edition` | `edition`、`inscriptions` 字符串数组 |
| `register-stock` | `serial`、`counter`、`cells`、`rails`，轨为 `face` 或 `face` 后接 `review` |
| `stock-delivery` | `counter`、`sheet`，短 CSV 有 `serial,cells,tracks` 列头，多轨以 `+` 拼接 |
| `sign` | `job`、`edition`、`serial` |
| `order-card`、`verify-order` | 工单号，返回或核对 `order` 文档 |
| `press` | 路径使用工单号，表单是 `press`、`serial`、`stamp` |
| `image`、`viewed`、`rail-proof` | 工单号，取得原扫描文档、结构化压印与印轨分格码 |
| `inspect` | 路径使用工单号，表单是 `scan`、`operator`、`image` |
| `attempts`、`readiness` | 工单号，取得验印历史或可领取扫描 |
| `claim` | 工单号，表单是 `ticket`、`scan`、`recipient`、`purpose` |
| `receipt`、`paper-receipt` | 票号，返回结构化领取券或可转交凭证 |

扫描文档列名按 `serial,rail,cell,style,text`，字段使用 CSV 标准引号规则。扫描的表头后至少有一处印痕，最大 96 处。轨、格、样式共同指向一个模具。即使顺序乱，重复或不匹配的模具仍能发现。格式正确但读数不符的扫描登记一次失败并返回可定位差异。登记的是扫件，领取另外核对所属工单、印次和用途。
