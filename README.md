# 纪念邮戳验印台

供藏票社交流会登记不具邮资的纪念券。值台接入制版带、登记卡纸、签发印次并收取独立扫件。兑换柜按成功扫描领取实物。

## 本机运行

Python 3.11 标准库，无需安装依赖。在项目根目录执行：

```bash
export PYTHONPATH=src
python3 -m unittest discover -s tests -v
python3 -m postmark --db data/demo.db demo
python3 -m postmark bench --size 120
python3 -m postmark fuzz --trials 1000 --seed 577
```

## 值台操作

`demo` 印出四格普通字样，验印后生成票号 `picked`。同一个数据库可继续查看证据：

```bash
python3 -m postmark --db data/demo.db records morning
python3 -m postmark --db data/demo.db rail-proof matinee
python3 -m postmark --db data/demo.db receipt picked
python3 -m postmark --db data/demo.db audit
```

`ingest 名称 文件 --chunk 3` 读取原始字节带，支持带 `R<格号>,<字元数>:<字样>` 更正记录的版次（每格原字样一次、至多更正一次）。`auto-sign` 复用 `sign` 的 `job`、`edition`、`serial` 字段且无模式字段：无更正时出交流柜洁版票，有更正时出校样柜改版校样票（面轨留原字样、更正格盖 `VOID`、`review` 轨印改正字样）。需提交 JSON 的命令末尾支持路径或 `-`。`python3 -m postmark -h` 列出命令，子命令 `-h` 显示参数。服务支持 `/healthz`、`/routes`、`/tape/{id}` 与 `/bench` 下同名值台动作。接口字段见 [接口说明](docs/SPEC.md)，部件边界见 [设计说明](docs/DESIGN.md)。

## 可选容器运行

```bash
docker compose up --build
```

当前端口 19772。数据库在服务的 `data` 卷中。
