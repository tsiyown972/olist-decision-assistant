# Olist 电商经营分析

查询巴西电商平台 Olist 的历史订单，按月比较销售额、订单量和客单价，查看不同品类和地区的销售变化。

## 演示

下载后打开 [explore.html](explore.html)，查看月度销售、州与品类交叉变化，以及历史偏离排名。

## 本地运行

下载并解压仓库，在项目目录下运行：

```bash
python -X utf8 app.py
```

使用 Python 3.11 或 3.12，无需安装第三方库。首次启动会从 Kaggle 下载约 45 MB 的公开数据，在本地生成 shop.db。也可以先把官方数据压缩包改名为 olist.zip 放在项目根目录。建库后浏览器会自动打开。按 Ctrl+C 停止服务。

后续启动默认离线使用 SQLite。cohorts.csv 保存按月份和配送状态汇总的复购与评分数据。如需用 DeepSeek 判断销售额分析需要查询哪些维度，运行 `python -X utf8 app.py --live`，在终端输入 API Key。在线模式会发送查询内容、指标定义和汇总结果，可能产生接口费用。

## 任务中心

启动后浏览器默认打开 `/tasks`。试着输入“2018年6月销售额为什么下降”，点击“生成计划”。取消买家分组后，计划从六步缩减为五步。确认执行后，展开各步查看参数和结果。州分析需要先选品类，并用商品明细复核交叉金额。

- 计划由本地规则生成，按下单月比较全平台销售额。在线模式只影响问答部分。指定品类或州请用交叉分析页。
- 快捷分析可选订单量与客单价、品类与地区或完整复盘。完整流程依次调用 sales、split、categories、states、verify、buyers。先根据全站变化方向选品类，再在该品类内选州。
- 每一步都会在本机 `runs/` 下保存结果。执行中断后可以继续，数据库更新后需新建任务。单机使用，请勿在多个进程同时操作同一任务。
- 草稿保存在任务记录中。批准后生成 Markdown 文件，拒绝会保留任务记录和意见。请勿公开任务记录。

### 工具与测试

`server7.py` 通过 MCP stdio 提供六个只读查询工具。根据本机目录修改 [配置示例](mcp.example.json) 中的两个路径。工具金额以分为单位。月度复盘的使用说明见 [SKILL.md](skills/olist-sales-review/SKILL.md)。

建库后运行以下命令。第一条做集成测试，第二条生成待审草稿，第三条列出任务。需要继续时运行 `python -X utf8 task7.py resume` 并在末尾加空格和列表中的实际编号。

```bash
python -X utf8 test7.py
python -X utf8 skills/olist-sales-review/scripts/preview.py 2018-06 full
python -X utf8 task7.py list
```

## 看板

下载后可以直接用浏览器打开以下文件。

- [月度经营](monthly.html)　按品类或州查看月度指标和环比变化。
- [配送与复购](delivery.html)　比较不同配送时效下的评分和复购情况。

## 统计口径

销售额按下单月统计最终送达的商品金额，单位为巴西雷亚尔，不含运费。月度环比可查 2017 年 2 月至 2018 年 8 月。最后一个月可能有尚未送达的订单。

月度看板按商品明细归类。配送专题按订单归类，一单包含多个品类时单列为 mixed。

当月复购率统计当月下单至少两次的买家占比。首单复购率从首次签收开始计算，只纳入能完整观察 30、60 或 90 天的买家。

## 数据与参考

[Olist 公开数据集](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) 经字段筛选、编号替换及汇总后用于本项目。数据及衍生数据按 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) 共享。月度分析参考 [Olist Weekly Business Review](https://github.com/IshithaReddy29/olist-weekly-business-review)。
