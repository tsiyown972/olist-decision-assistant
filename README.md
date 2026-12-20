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
