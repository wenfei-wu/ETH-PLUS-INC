<picture>
  <source media="(prefers-color-scheme: dark)" srcset="inc-v1.2/assets/eth-plus-dark.png">
  <img src="inc-v1.2/assets/eth-plus.png" alt="高通量以太网联盟 ETH+ Consortium" width="300">
</picture>

# ETH-PLUS-INC

**高通量以太网（ETH+）协议 · 在网计算（In-Network Collective，INC）技术规范**

文档版本 v1.2 · 2026年10月18日 · 高通量以太网联盟（ETH+ Consortium）

ETH+ INC 让以太网交换机在转发报文的同时完成集合通信中的规约和复制。以 AllReduce 为例，各主机的数据沿聚合树上行，交换机逐级规约，根节点再把结果沿树复制给全部成员。

**[阅读 v1.2 技术总览](inc-v1.2/README.md)**　·　[系统组成](inc-v1.2/README.md#系统组成)　·　[三种实现模式](inc-v1.2/README.md#三种交换机实现模式)　·　[通信组的生命周期](inc-v1.2/README.md#通信组的生命周期)

> **English summary.** ETH+ INC specifies in-network collectives (AllReduce, Reduce, Broadcast and derived primitives) over standard RoCEv2 Ethernet. The three volumes cover the data plane, the cluster controller with its OpenINC protocol, and the on-switch agent. The documents are in Chinese.

## 从这里开始

| 分册 | 规定什么 | 主要读者 | PDF 下载 |
| --- | --- | --- | --- |
| [第 1 册　概况和数据平面](inc-v1.2/docs/01-data-plane.md) | 体系结构、编程接口、报文格式、查询表，三种交换机实现模式的流程、算法和参数 | 交换芯片、通信库、网卡开发者 | [下载 PDF](inc-v1.2/assets/pdf/ETH-PLUS-INC-v1.2-01-data-plane.pdf) |
| [第 2 册　控制平面（集群）](inc-v1.2/docs/02-cluster-control.md) | 控制器 IncManager 的子系统和状态模型，OpenINC 协议，通信组的创建与销毁，放置策略，容错 | 控制器、集群调度和运维开发者 | [下载 PDF](inc-v1.2/assets/pdf/ETH-PLUS-INC-v1.2-02-cluster-control.pdf) |
| [第 3 册　控制平面（交换机）](inc-v1.2/docs/03-switch-control.md) | 交换机代理 IncAgent 的三个模块，配置如何经 SONiC 风格的数据库下发到芯片，故障上报和读回 | 交换机操作系统、SAI 和驱动开发者 | [下载 PDF](inc-v1.2/assets/pdf/ETH-PLUS-INC-v1.2-03-switch-control.pdf) |

> **说明**：PDF 版与网页版内容相同；网页版方便在线阅读，并支持通过 Pull Request 提交勘误和修改意见。

第一次阅读，建议先看第 1 册的[系统体系结构](inc-v1.2/docs/01-data-plane.md#21-系统体系结构)和[服务模型](inc-v1.2/docs/01-data-plane.md#22-服务模型)。三册共用这两节定义的聚合树、边、流和端点。

## 反馈

发现错误或有修改建议，请提交 [Issue](https://github.com/ETH-PLUS/ETH-PLUS-INC/issues)，并注明文档版本、分册和节号。

## 版权

Copyright © 2026 ETH+ Consortium. All rights reserved.
