# 旧文锚文本修复清单（搜索权重已有，改锚文本即可）

> 原则：不改正文（避免平台重新审核），只把指向 GitHub 的链接锚文本从 "ProtoForge" 改成品类词短语。

## 需要改的（自己账号可编辑）

| 平台 | 文章 | 现锚文本 | 改为 |
|---|---|---|---|
| 博客园 | [从零写一个支持 32 种工业协议的仿真平台](https://www.cnblogs.com/suoten/p/23751972) | "ProtoForge"（正文链接） | `ProtoForge — open-source Modbus/S7 simulator in Docker`；顺带正文开头 "32 种协议" 旁加一句「（截至 2026-12 已达 39 种，见 GitHub README）」 |
| ITPUB | [Kepware连不上仿真设备?把PLC联调搬进笔记本](http://blog.itpub.net/70050062/viewspace-3194904/) | "ProtoForge" | `ProtoForge — industrial protocol simulator (Modbus/S7/OPC-UA, Docker)`；正文 "34 种协议" 更新为 39 |
| InfoQ | [Modbus并发压测:从开十几个窗口到一套可复现的体系](https://xie.infoq.cn/article/43e1fbac6a4da26bd7c539a8c) | "ProtoForge（工业协议仿真平台）" | `ProtoForge — 工业协议仿真平台（Modbus/S7/OPC-UA，Docker，39 协议）`；"28 种协议" 更新为 39 |

## 无法改正文的（评论区更正，已完成/待做）

- ✅ 腾讯云 [手把手评测](https://developer.cloud.tencent.com.cn/article/2661030?policyId=1003)（"49 种模板"）——已发评论更新
- ⏳ 搜狐 [ProtoForge:告别硬件依赖](https://m.sohu.com/a/1017105621_122761355/)（"15 种协议"）——搜狐号若可登录则编辑正文，否则忽略（权重低）

## 锚文本为什么重要

搜索引擎用锚文本理解目标页主题。所有外链都只写 "ProtoForge" 时，搜索引擎无法把它和
"Modbus simulator Docker" 这类查询建立关联——这就是品类词查询里查无此人的主因之一。
