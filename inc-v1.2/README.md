<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/eth-plus-dark.png">
  <img src="assets/eth-plus.png" alt="高通量以太网联盟 ETH+ Consortium" width="300">
</picture>

# ETH-PLUS-INC

**高通量以太网（ETH+）协议 · 在网计算（In-Network Collective，INC）技术规范**

文档版本 v1.2 · 2026年10月18日 · 高通量以太网联盟（ETH+ Consortium）

ETH+ INC 让以太网交换机在转发报文的同时完成集合通信中的规约和复制。以 AllReduce 为例，各主机的数据沿聚合树上行，交换机逐级规约，根节点再把结果沿树复制给全部成员。

本目录收录规范的三个分册，覆盖数据平面、集群控制平面和交换机控制平面。

> **English summary.** ETH+ INC specifies in-network collectives (AllReduce, Reduce, Broadcast and derived primitives) over standard RoCEv2 Ethernet. The three volumes cover the data plane, the cluster controller with its OpenINC protocol, and the on-switch agent. The documents are in Chinese.

## 从这里开始

| 分册 | 规定什么 | 主要读者 | PDF 下载 |
| --- | --- | --- | --- |
| [第 1 册　概况和数据平面](docs/01-data-plane.md) | 体系结构、编程接口、报文格式、查询表，三种交换机实现模式的流程、算法和参数 | 交换芯片、通信库、网卡开发者 | [下载 PDF](assets/pdf/ETH-PLUS-INC-v1.2-01-data-plane.pdf) |
| [第 2 册　控制平面（集群）](docs/02-cluster-control.md) | 控制器 IncManager 的子系统和状态模型，OpenINC 协议，通信组的创建与销毁，放置策略，容错 | 控制器、集群调度和运维开发者 | [下载 PDF](assets/pdf/ETH-PLUS-INC-v1.2-02-cluster-control.pdf) |
| [第 3 册　控制平面（交换机）](docs/03-switch-control.md) | 交换机代理 IncAgent 的三个模块，配置如何经 SONiC 风格的数据库下发到芯片，故障上报和读回 | 交换机操作系统、SAI 和驱动开发者 | [下载 PDF](assets/pdf/ETH-PLUS-INC-v1.2-03-switch-control.pdf) |

> **说明**：PDF 版与网页版内容相同；网页版方便在线阅读，并支持通过 Pull Request 提交勘误和修改意见。

第一次阅读，建议先看第 1 册的[系统体系结构](docs/01-data-plane.md#21-系统体系结构)和[服务模型](docs/01-data-plane.md#22-服务模型)。三册共用这两节定义的聚合树、边、流和端点。

## 设计要点

- **数据平面承载于 RoCEv2。** 不引入私有报头。报文所属的通信组由 `(SIP, DIP, Dest-QP)` 识别，调用参数放在控制分组的 32 位立即数中。主机使用标准 RoCE 网卡和 RDMA Verbs。见[报文格式](docs/01-data-plane.md#31-报文格式)。
- **一套抽象，三种实现。** 聚合树和端点的抽象不变，交换机可按硬件能力选择连接终结、连接转换或连接增强。见[多态模式](docs/01-data-plane.md#24-数据平面多态模式)。
- **控制器集中决策。** IncManager 负责放置、资源分配和配置下发，节点不自主决策。仅控制器失联、数据路径仍正常时，已安装的规则保留，已建立的通信组可继续运行。见[故障检测和转移](docs/02-cluster-control.md#62-故障检测和转移)。
- **意图与执行分离。** 配置意图和设备实际状态分开保存，由周期巡检核对。见[一致性检查](docs/02-cluster-control.md#61-配置与状态一致性检查)。

## 系统组成

[![ETH+ INC 体系结构：应用、CommLib、RoCE 网卡、IncEngine、IncAgent 和 IncManager 之间的六类接口](assets/figures/inc-1-01.svg)](assets/figures/inc-1-01.svg)

图中 (a)–(f) 六类接口的定义见[第 1 册图 1](docs/01-data-plane.md#图-1-在网计算体系结构分层模型组件与组件间接口)。

| 组件 | 位置 | 职责 |
| --- | --- | --- |
| CommLib | 主机 | 提供集合通信接口，切分张量，控制发送窗口，组装结果 |
| RoCE NIC | 主机 | 标准网卡，收发 RoCEv2 报文，生成 ACK 和 NAK |
| IncEngine | 交换机数据平面 | 解析报文，执行聚合、复制、头部改写和转发 |
| IncAgent | 交换机控制平面 | 接收控制器的配置并安装到芯片，上报能力、端口状态和故障 |
| IncManager | 集群控制器 | 发现拓扑，构建聚合树，分配资源，下发交换机和主机配置 |

基本原语为 AllReduce、Reduce 和 Broadcast。[派生原语](docs/01-data-plane.md#8-派生原语) Barrier、ReduceScatter 和 AllGather 由它们组合得到。

## 三种交换机实现模式

| 比较项 | [Mode-I　连接终结](docs/01-data-plane.md#5-交换机连接终结模式mode-i) | [Mode-II　连接转换](docs/01-data-plane.md#6-交换机连接转换模式mode-ii) | [Mode-III　连接增强](docs/01-data-plane.md#7-交换机连接增强模式mode-iii) |
| --- | --- | --- | --- |
| 处理粒度 | 消息 | 报文 | 报文 |
| 可靠传输 | 交换机终结 RoCE 连接 | 端到端，由主机重传 | 逐跳确认和重传 |
| 流控范围 | 单跳 | 端到端 | 单跳 |
| 交换机逻辑 | 最复杂 | 最简单 | 居中 |
| 理想载荷估算 | 约 `(D+1)×2BL` | `4(H−1)BL` | `4BL` |
| 丢包容忍 | 强 | 弱 | 强 |

`D` 为聚合树节点度，`H` 为树深度，`B` 为链路单向带宽，`L` 为一跳时延。表中数值为理想载荷估算，实际容量按窗口、分片与管道数计算。详见[正确性与模式分析](docs/01-data-plane.md#9-正确性与模式分析)。

同一通信组内的所有交换机必须运行同一模式。

## 通信组的生命周期

[![建组时序：CommLib 创建并加入通信组，IncManager 分配资源，依次配置交换机和主机，全部确认后返回成功](assets/figures/inc-0-00.svg)](assets/figures/inc-0-00.svg)

应用从控制器取得 GID 后，经自有的带外通道分发给全部成员。每个成员在本地创建 QP，再各自上报端点。控制器收齐全部成员后才分配资源。

| 阶段 | 主机与数据平面 | 集群控制平面 | 交换机控制平面 |
| --- | --- | --- | --- |
| 初始化 | [组件启动](docs/01-data-plane.md#41-系统初始化) | [能力上报与拓扑发现](docs/02-cluster-control.md#24-工作流程系统初始化) | [本机启动](docs/03-switch-control.md#231-交换机初始化)、[接入集群](docs/03-switch-control.md#232-系统初始化) |
| 建组 | [创建并上报 QP](docs/01-data-plane.md#42-通信组初始化与销毁) | [Create、Join 与放置](docs/02-cluster-control.md#25-工作流程运行时通信组创建) | [安装规则](docs/03-switch-control.md#233-通信组初始化) |
| 调用 | [五步处理流程](docs/01-data-plane.md#43-集合通信调用总流程) | 不参与 | 不参与 |
| 异常 | [回退与系统容错](docs/01-data-plane.md#10-回退与系统容错) | [系统稳健性](docs/02-cluster-control.md#6-系统稳健性) | [校验与回滚](docs/03-switch-control.md#43-顺序校验与回滚) |
| 销毁 | [关闭通信组](docs/01-data-plane.md#42-通信组初始化与销毁) | [先主机、后交换机](docs/02-cluster-control.md#26-工作流程运行时通信组销毁) | [逆序删除](docs/03-switch-control.md#234-通信组销毁) |

## 常用参数

| 项目 | 取值 | 出处 |
| --- | --- | --- |
| 数据通道 | RoCEv2，UDP 目的端口 4791 | [第 1 册 3.1](docs/01-data-plane.md#31-报文格式) |
| 数据类型 | FP32、FP16、BF16、FP8（E4M3FN、E5M2）、INT32；INT16、INT8 可选 | [第 1 册 3.1](docs/01-data-plane.md#31-报文格式) |
| 规约算子 | SUM、MAX、MIN | [第 1 册 3.1](docs/01-data-plane.md#31-报文格式) |
| 控制通道 | OpenINC，TCP / TLS 1.3；交换机端口 6675，主机端口 6676 | [第 2 册 3.1.3](docs/02-cluster-control.md#313-信道) |
| OpenINC 线编码版本 | `0x0024`，与文档版本 v1.2 是两个独立的标识 | [第 2 册 7.1.1](docs/02-cluster-control.md#711-消息公共头) |
| 超时与周期 | 保活、拓扑探索、入组、巡检等的缺省值 | [第 2 册 9](docs/02-cluster-control.md#9-参数与默认值)、[第 3 册 6.5](docs/03-switch-control.md#65-参数与默认值) |

OpenINC 的 RPC 接口定义与公共头示例不单独构成完整的序列化规范。互通前须约定传输绑定，详见[信道](docs/02-cluster-control.md#313-信道)与[RPC 接口定义](docs/02-cluster-control.md#712-rpc-接口定义)。

## 阅读约定

- 正文用 **MUST**、**MUST NOT**、**SHOULD**、**MAY** 标明要求等级。
- 第 1 册 [6.6](docs/01-data-plane.md#66-算法规范性伪代码) 和 [7.8](docs/01-data-plane.md#78-算法规范性伪代码) 的伪代码是规范性内容。第 2 册[第 7 节](docs/02-cluster-control.md#7-系统实现方法参考)和第 3 册[第 6 节](docs/03-switch-control.md#6-系统实现方法参考)是实现参考。
- 分册插图可点击放大，图下可展开 LaTeX TikZ 源码和等宽字符图。插图索引见[第 1 册](docs/01-data-plane.md#插图索引)、[第 2 册](docs/02-cluster-control.md#插图索引)和[第 3 册](docs/03-switch-control.md#插图索引)。

## 版本目录结构

```text
inc-v1.2/
├── README.md
├── docs/
│   ├── 01-data-plane.md         第 1 册　概况和数据平面
│   ├── 02-cluster-control.md    第 2 册　控制平面（集群）
│   └── 03-switch-control.md     第 3 册　控制平面（交换机）
└── assets/
    ├── eth-plus.png             联盟标识（浅色背景）
    ├── eth-plus-dark.png        联盟标识（深色背景）
    ├── figures/                 插图，命名为 inc-<册号>-<图号>.svg
    └── pdf/                     三册规范 PDF 发布版
```

## 反馈

发现错误或有修改建议，请提交 [Issue](https://github.com/ETH-PLUS/ETH-PLUS-INC/issues)，并注明文档版本、分册和节号。

## 相关工作

三种模式的抽象与分析可参考 [EPIC: Abstraction and Polymorphism of In-Network Collectives on Ethernet](https://arxiv.org/abs/2605.18683)。参考文献见各册末尾。

## 版权

Copyright © 2026 ETH+ Consortium. All rights reserved.
