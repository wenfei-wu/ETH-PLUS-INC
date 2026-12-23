# 在网计算　第 1 册　概况和数据平面

高通量以太网协议 v1.2　ETH+ In-Network Collective　2026年10月18日

[三册总览](../README.md)　[第 2 册 控制平面（集群）](02-cluster-control.md)　[第 3 册 控制平面（交换机）](03-switch-control.md)

**本册导读**　[系统模型](#2-业务场景与部署模型)　[报文格式](#31-报文格式)　[连接终结模式](#5-交换机连接终结模式mode-i)　[连接转换模式](#6-交换机连接转换模式mode-ii)　[连接增强模式](#7-交换机连接增强模式mode-iii)

## 目录

- [插图索引](#插图索引)
- [1 范围与术语](#1-范围与术语)
- [2 业务场景与部署模型](#2-业务场景与部署模型)
- [3 数据结构](#3-数据结构)
- [4 整体工作流程](#4-整体工作流程)
- [5 交换机连接终结模式（Mode-I）](#5-交换机连接终结模式mode-i)
- [6 交换机连接转换模式（Mode-II）](#6-交换机连接转换模式mode-ii)
- [7 交换机连接增强模式（Mode-III）](#7-交换机连接增强模式mode-iii)
- [8 派生原语](#8-派生原语)
- [9 正确性与模式分析](#9-正确性与模式分析)
- [10 回退与系统容错](#10-回退与系统容错)
- [11 安全与多租户隔离](#11-安全与多租户隔离)
- [12 与其他两份规范的接口](#12-与其他两份规范的接口)
- [13 参考文献](#13-参考文献)

## 插图索引

| 图号 | 内容 | 放大 |
| --- | --- | --- |
| [图 1](#图-1-在网计算体系结构分层模型组件与组件间接口) | 分层模型与六类接口 | [SVG](../assets/figures/inc-1-01.svg) |
| [图 2](#图-2-聚合树边端点ep1ep12与数据流向示例) | 聚合树与端点配对 | [SVG](../assets/figures/inc-1-02.svg) |
| [图 3](#图-3-rocev2-报文承载结构) | RoCEv2 字段顺序 | [SVG](../assets/figures/inc-1-03.svg) |
| [图 4](#图-4-三个基本原语在一台叶交换机上的路由拓扑与端点编号同图2) | 三种原语的叶节点路由 | [SVG](../assets/figures/inc-1-04.svg) |
| [图 5](#图-5-commlib-滑动窗口流控allreduce) | 滑动窗口与完成通知 | [SVG](../assets/figures/inc-1-05.svg) |
| [图 6](#图-6-mode-i-分层架构应用层-ps--每边一条被终结的-roce-连接) | Mode-I 分层与连接 | [SVG](../assets/figures/inc-1-06.svg) |
| [图 7](#图-7-mode-ii-单节点模块流水线lookuptable-按报文类别分派到三条通路) | Mode-II 报文分派 | [SVG](../assets/figures/inc-1-07.svg) |
| [图 8](#图-8-mode-ii-allreduce-四阶段ab-为数据面聚合与广播cd-为-ack-反射闭环) | 聚合、广播与 ACK 反射 | [SVG](../assets/figures/inc-1-08.svg) |
| [图 9](#图-9-mode-iii-单节点模块流水线新增-ack-收发与逐跳重传虚线为触发关系) | Mode-III 触发与重传 | [SVG](../assets/figures/inc-1-09.svg) |
| [图 10](#图-10-管道抽象pipe) | 管道与收发状态 | [SVG](../assets/figures/inc-1-10.svg) |
| [图 11](#图-11-传输效率对比存储转发粒度) | 包交换与消息交换 | [SVG](../assets/figures/inc-1-11.svg) |

## 1 范围与术语

### 1.1 范围

本册规定在网计算（In-Network Collective，INC）系统的组成、对应用提供的集合通信服务、报文携带的协议语义，以及交换机参与集合通信的方式。对于三种实现模式，本册分别规定数据结构、处理流程和参数约束。

[第 2 节](#2-业务场景与部署模型)定义三册共用的体系结构、服务模型，以及聚合树和端点的抽象。第 2 册和第 3 册沿用这些定义。

**三册分工**：

| 册 | 规定内容 | 不规定 |
| --- | --- | --- |
| 本册《概况和数据平面》 | 系统概况与抽象模型；报文格式、流识别与查询表；三种模式的转发与聚合语义、状态、算法与参数 | 抽象对象的配置职责及配置方法 |
| 第 2 册[《控制平面（集群）》](02-cluster-control.md) | 集群控制器 IncManager 的内部子系统；配置下发的责任方、协议及顺序；OpenINC 线协议 | 单台交换机上的配置实现 |
| 第 3 册[《控制平面（交换机）》](03-switch-control.md) | 一台交换机上 IncAgent 的模块划分、状态存储与工作流程；配置到芯片对象的映射 | 集群级放置与分配；芯片内部实现 |

本册不涉及：控制器与交换机代理的内部实现、放置与资源分配算法、芯片内部微架构、具体编程语言绑定。

### 1.2 术语

| 术语 | 含义 |
| --- | --- |
| 在网计算（INC） | 由网络设备（交换机）直接参与集合通信的计算，把规约、复制等操作从端侧卸载到转发路径上 |
| 集合通信 / 原语 | 一组进程间的固定通信模式；本规范直接支持 AllReduce、Reduce、Broadcast 三个基本原语，其余原语由其派生（[第 8 节](#8-派生原语)） |
| 通信组 | 参与一次集合通信的全部进程及其网络资源的集合；由控制平面创建与销毁，全局标识为 GID |
| 聚合树（IncTree） | 一个通信组的逻辑拓扑：每个 rank 映射到一个叶节点，非叶节点为网络中的聚合 / 复制点，树指定一个根（[2.2 节](#22-服务模型)） |
| 边（Edge）/ 流（Flow） | 边是聚合树上连接两节点的无向逻辑通道，可跨多条物理链路；边上同一方向的数据分组构成一条流 |
| 端点（Endpoint） | 一条边在其某一节点上的落点，由 `<IP, QP>` 二元组定位；持有该流的发送状态与接收状态（[2.2 节](#22-服务模型)） |
| 上行 / 下行 | 上行 = 叶向根方向（随路聚合）；下行 = 根向叶方向（随路复制） |
| CommLib | 主机侧通信库：切分张量、施加窗口流控、经标准 RDMA Verbs 收发、组装结果（[2.3](#23-用户编程接口)、[4.4](#44-协议栈与网卡行为) 节） |
| IncEngine | 交换机数据平面的在网计算处理单元：查询表 + 算子流水线 + 聚合缓冲 + 管道 |
| IncAgent | 交换机侧控制代理，负责将控制器下发的配置应用于 IncEngine；详见第 3 册 |
| IncManager | 集群控制器：构建聚合树、分配资源、下发配置；详见第 2 册 |
| Mode-I / II / III | 数据平面的三种实现模式：连接终结 / 连接转换 / 连接增强（[2.4 节](#24-数据平面多态模式)），对应不同能力的交换机 |
| 资源块（RB） | 交换机片上 SRAM 的最小分配单元，承载 `payload` / `degree` / `arrived` 等状态数组 |
| 管道（Pipe） | Mode-III 的传输状态抽象：一段带序号窗口的聚合 / 复制通道（[7.2 节](#72-管道pipe抽象)） |
| 控制分组 / 数据分组 | 控制分组为单包 `SEND Only with Immediate`，承载本次原语的调用参数；数据分组载荷为聚合对象，长度为精准一个 MTU（[3.1 节](#31-报文格式)） |

### 1.3 符号表

| 符号 | 含义 |
| --- | --- |
| `U` | 最大传输单元 MTU，单位为字节 |
| `M` | 每条消息的 MTU 数，消息按 `M × U` 字节计。长度可变时，按该组允许的最大 MTU 数计算窗口上界 |
| `W` | 端侧协议栈滑动窗口长度，单位为消息（一个窗口为 `M×W×U` 字节） |
| `N` | 状态数组长度，单位为报文槽。流量模式数量 `2N+1` 中的 `N` 局部指组内成员数，与槽数无关 |
| `H` | 聚合树从根到最深叶的层数，根为第 1 层，最长单向路径有 `H−1` 跳 |
| `D` | 聚合树节点度（扇入度参考值） |
| `B` | 单向有效带宽，单位为字节/秒。以比特/秒表示时先除以 8 |
| `L` | 单跳单向时延，单位为秒 |
| `S` | 一次原语调用传输的应用数据总量，单位为字节 |
| `PSN` | RoCE BTH 报文序列号（Packet Sequence Number） |
| `FAN-IN` | 某聚合点入向端点数（聚合完成判定阈值） |
| `r` | 报文传输成功率（`1-r` 为丢包率） |

[返回目录](#目录)

## 2 业务场景与部署模型

### 2.1 系统体系结构

在网计算（In-Network Collective，INC）系统由交换机的在网计算引擎（IncEngine）、服务器端侧协议栈（CommLib）、控制器（IncManager，含交换机上的代理 IncAgent）构成。本册规定数据平面行为；控制器行为见[《控制平面（集群）》](02-cluster-control.md)，单交换机配置对象模型见[《控制平面（交换机）》](03-switch-control.md)。

#### 图 1 在网计算体系结构：分层模型、组件与组件间接口

图中左右两侧为对称主机，中间为控制平面与交换机；虚线表示控制平面链路与层间接口，实线表示数据平面链路。

[![第 1 册图 1 · 分层模型与六类接口](../assets/figures/inc-1-01.svg)](../assets/figures/inc-1-01.svg)

[放大查看图 1（SVG）](../assets/figures/inc-1-01.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 1 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % Layer labels on right side
  \node[font=\sffamily\footnotesize\bfseries, text=mutedCol, anchor=west] at (13.3, 6.2) {APPLICATION};
  \node[font=\sffamily\footnotesize\bfseries, text=mutedCol, anchor=west] at (13.3, 4.35) {COL. COM. LIB.};
  \node[font=\sffamily\footnotesize\bfseries, text=mutedCol, anchor=west] at (13.3, 2.35) {TRANSPORT};
  \node[font=\sffamily\footnotesize\bfseries, text=mutedCol, anchor=west] at (13.3, 0.7) {NETWORK LAYER};

  % Left Host outer box
  \draw[grpbox] (0, 1.35) rectangle (3.7, 7.05);
  \node[font=\sffamily\small\bfseries, text=textCol] at (1.85, 7.35) {Host};
  \node[basebox, minimum width=1.35cm, minimum height=0.75cm] (lg1) at (1.05, 6.2) {GPU};
  \node[basebox, minimum width=1.35cm, minimum height=0.75cm] (lg2) at (2.65, 6.2) {GPU};
  \draw[dotline] (0.15, 5.3) -- (3.55, 5.3) node[midway, fill=grpFill, inner sep=2pt, font=\sffamily\footnotesize] {(a)};
  \node[basebox, minimum width=2.95cm, minimum height=0.8cm] (lcl) at (1.85, 4.35) {CommLib};
  \draw[dotline] (0.15, 3.45) -- (3.55, 3.45) node[midway, fill=grpFill, inner sep=2pt, font=\sffamily\footnotesize] {(b)};
  \draw[draw=dataStroke, fill=white, rounded corners=2pt, line width=0.8pt] (0.35, 1.6) rectangle (3.35, 3.05);
  \node[font=\sffamily\scriptsize\bfseries, text=dataText, anchor=west] at (0.48, 2.82) {NIC};
  \node[databox, minimum width=2.2cm, minimum height=0.75cm] (lnic) at (1.85, 2.15) {RoCE};

  % Right Host outer box
  \draw[grpbox] (9.1, 1.35) rectangle (12.8, 7.05);
  \node[font=\sffamily\small\bfseries, text=textCol] at (10.95, 7.35) {Host};
  \node[basebox, minimum width=1.35cm, minimum height=0.75cm] (rg1) at (10.15, 6.2) {GPU};
  \node[basebox, minimum width=1.35cm, minimum height=0.75cm] (rg2) at (11.75, 6.2) {GPU};
  \draw[dotline] (9.25, 5.3) -- (12.65, 5.3) node[midway, fill=grpFill, inner sep=2pt, font=\sffamily\footnotesize] {(a)};
  \node[basebox, minimum width=2.95cm, minimum height=0.8cm] (rcl) at (10.95, 4.35) {CommLib};
  \draw[dotline] (9.25, 3.45) -- (12.65, 3.45) node[midway, fill=grpFill, inner sep=2pt, font=\sffamily\footnotesize] {(b)};
  \draw[draw=dataStroke, fill=white, rounded corners=2pt, line width=0.8pt] (9.45, 1.6) rectangle (12.45, 3.05);
  \node[font=\sffamily\scriptsize\bfseries, text=dataText, anchor=west] at (9.58, 2.82) {NIC};
  \node[databox, minimum width=2.2cm, minimum height=0.75cm] (rnic) at (10.95, 2.15) {RoCE};

  % Center Control Plane
  \node[font=\sffamily\small\bfseries, text=ctrlText] at (6.4, 7.35) {Control Plane};
  \node[ctrlbox, minimum width=3.1cm, minimum height=0.85cm] (im) at (6.4, 6.2) {IncManager};

  % Center Switch outer box
  \draw[grpbox, fill=bandFill] (4.55, 0.1) rectangle (8.25, 3.15);
  \node[font=\sffamily\scriptsize\bfseries, text=textCol, anchor=west] at (4.7, 2.92) {Switch};
  \node[ctrlbox, minimum width=2.8cm, minimum height=0.75cm] (ia) at (6.4, 2.2) {IncAgent};
  \node[databox, minimum width=2.8cm, minimum height=0.75cm] (ie) at (6.4, 0.7) {IncEngine};

  % Control links (dashed) with junction dot at (6.4, 4.35)
  \draw[dasharr] (im.south) -- (ia.north) node[pos=0.22, right=2pt, font=\sffamily\footnotesize] {(e)};
  \draw[dashbi] (lcl.east) -- (rcl.west) node[pos=0.32, fill=white, inner sep=2pt, font=\sffamily\footnotesize] {(d)};
  \fill[lineCol] (6.4, 4.35) circle (1.8pt);

  % Switch internal config (solid)
  \draw[solidarr] (ia.south) -- (ie.north) node[midway, right=2pt, font=\sffamily\footnotesize] {(f)};

  % Data plane links (solid)
  \draw[solidarr] (lnic.south) |- (ie.west) node[pos=0.72, fill=white, inner sep=2pt, font=\sffamily\footnotesize] {(c)};
  \draw[solidarr] (rnic.south) |- (ie.east) node[pos=0.72, fill=white, inner sep=2pt, font=\sffamily\footnotesize] {(c)};

  % Subtle legend
  \draw[dashbi] (1.6, -0.55) -- (2.5, -0.55);
  \node[anchor=west, font=\sffamily\footnotesize, text=mutedCol] at (2.6, -0.55) {虚线 = 控制平面链路与层间接口};
  \draw[solidarr] (7.6, -0.55) -- (8.5, -0.55);
  \node[anchor=west, font=\sffamily\footnotesize, text=mutedCol] at (8.6, -0.55) {实线 = 数据平面链路};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 1 的等宽原图</summary>

```text
        Host                  Control Plane                  Host
┌──────────────────┐                                 ┌──────────────────┐
│ ┌─────┐  ┌─────┐ │       ┌─────────────────┐       │ ┌─────┐  ┌─────┐ │  APPLICATION
│ │ GPU │  │ GPU │ │       │    IncManager   │       │ │ GPU │  │ GPU │ │
│ └─────┘  └─────┘ │       └────────┬────────┘       │ └─────┘  └─────┘ │
├┈┈┈┈┈┈ (a) ┈┈┈┈┈┈┈┤                ╎ (e)            ├┈┈┈┈┈┈ (a) ┈┈┈┈┈┈┈┤
│┌────────────────┐│                ╎                │┌────────────────┐│  COL. COM. LIB.
││    CommLib     ││◄╌╌╌╌╌╌ (d) ╌╌╌╌┼╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌►││    CommLib     ││
│└────────────────┘│                ╎                │└────────────────┘│
├┈┈┈┈┈┈ (b) ┈┈┈┈┈┈┈┤                ╎                ├┈┈┈┈┈┈ (b) ┈┈┈┈┈┈┈┤
│┌ NIC ───────────┐│    ┌── Switch ─┼───────────┐    │┌ NIC ───────────┐│  TRANSPORT
││  ┌──────────┐  ││    │  ┌────────▼────────┐  │    ││  ┌──────────┐  ││
││  │   RoCE   │  ││    │  │     IncAgent    │  │    ││  │   RoCE   │  ││
││  └────┬─────┘  ││    │  └────────┬────────┘  │    ││  └────┬─────┘  ││
│└───────┼────────┘│    │           │ (f)       │    │└───────┼────────┘│
└────────┼─────────┘    │  ┌────────▼────────┐  │    └────────┼─────────┘
         └──── (c) ────►│  │    IncEngine    │  │◄──── (c) ───┘            NETWORK LAYER
                        │  └─────────────────┘  │
                        └───────────────────────┘
```

</details>

- **(a)** data IO via collectives —— GPU/应用 与 CommLib 之间：集合通信原语调用（张量粒度）
- **(b)** message IO via verbs —— CommLib 与 RoCE 网卡之间：标准 RDMA Verbs（消息粒度）
- **(c)** packet IO —— 网卡与 IncEngine 之间：标准 RoCEv2 报文（报文粒度，UDP 目的端口 4791）
- **(d)** IncManager 与 CommLib 之间：通信组申请/销毁、能力查询（gRPC，见[《控制平面（集群）》](02-cluster-control.md)北向）
- **(e)** IncManager 与 IncAgent 之间：南向控制信道（见[《控制平面（集群）》](02-cluster-control.md)）
- **(f)** IncAgent 与 IncEngine 之间：寄存器/查询表配置（见[《控制平面（交换机）》](03-switch-control.md)）

等宽原图中，虚线（╎ ╌ ┈）= 控制平面链路与层间接口；实线 = 数据平面链路

IncManager + IncAgent 构成控制平面；IncEngine 位于网络层，为数据平面的在网计算引擎；

RoCE NIC 为标准网卡，无硬件改动

**数据路径由三类组件分层协作**：

- CommLib：位于主机端的通信库，北向向应用提供集合通信原语，南向经标准 RDMA Verbs 与网卡交换数据；负责张量切分、应用层窗口流控、结果组装。
- RoCE NIC：位于主机端的网卡，执行标准 RDMA，不做硬件改动，以 RoCEv2 报文与 IncEngine 互操作（含 ACK/NAK 生成）。
- IncEngine：位于交换机的计算组件，报文级解析、聚合/复制、头部改写与转发；按模式可选地承担可靠传输。

控制路径上，IncManager 经 RPC 与 CommLib、IncAgent 协调；IncAgent 以寄存器/表项更新方式配置 IncEngine。数据面与控制面解耦，控制流量经独立信道或带内独立 TC 队列，不与 RDMA 数据竞争。

### 2.2 服务模型

一个并行程序运行时由若干进程组成，每个进程有程序内唯一标识符，称作进程号（rank）。进程间的固定通信模式称作集合通信。

聚合树（IncTree）：一个通信组的逻辑拓扑以聚合树描述。每个 rank 映射到一个叶节点，非叶节点为网络中的聚合/复制点（交换机），树被指定一个根（root）。树上连接两节点的逻辑边（Edge）是无向的，可跨多条物理链路；边上同方向的数据分组构成一条流（Flow）。

端点（Endpoint）：一条边在其两个节点上各有一个端点，由 `<IP, QP>` 二元组（关联主机网卡或交换机端口）定位。一个节点可连接多条边，这些边在该节点上的端点互不相同。一条流的传输状态由源端点的发送状态与宿端点的接收状态构成；节点内流从一条边到另一条边的路由可描述为从一个端点到另一个端点。聚合树抽象同样适用于以加速器为中心的拓扑（非叶节点位于加速器上）。

端点与 rank 解耦：端点的设置与物理拓扑相关，而进程的分配不与物理拓扑绑定。网卡数 ≥ 进程数时，可每进程一个端点组成大通信组；网卡数 &lt; 进程数时，部分进程先做机内本地规约，再由代表进程启动端点进行机间通信。

#### 图 2 聚合树、边、端点（ep1..ep12）与数据流向示例

每条边的标注按从上到下的顺序给出两端的端点编号。

[![第 1 册图 2 · 聚合树与端点配对](../assets/figures/inc-1-02.svg)](../assets/figures/inc-1-02.svg)

[放大查看图 2（SVG）](../assets/figures/inc-1-02.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 2 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
  eplbl/.style={font=\ttfamily\footnotesize, text=textCol},
  tierlbl/.style={font=\sffamily\footnotesize, text=mutedCol},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % Top root switch
  \node[ctrlbox, minimum width=7.2cm, minimum height=0.85cm] (s3) at (5.1, 5.5) {\textbf{S3 (root)}};

  % Middle leaf switches
  \node[databox, minimum width=3.4cm, minimum height=0.85cm] (s1) at (2.2, 2.7) {\textbf{S1}};
  \node[databox, minimum width=3.4cm, minimum height=0.85cm] (s2) at (8.0, 2.7) {\textbf{S2}};

  % Bottom rank nodes
  \node[basebox, minimum width=1.6cm, minimum height=0.75cm] (r0) at (1.0, 0.0) {\ttfamily rank0};
  \node[basebox, minimum width=1.6cm, minimum height=0.75cm] (r1) at (3.4, 0.0) {\ttfamily rank1};
  \node[basebox, minimum width=1.6cm, minimum height=0.75cm] (r2) at (6.8, 0.0) {\ttfamily rank2};
  \node[basebox, minimum width=1.6cm, minimum height=0.75cm] (r3) at (9.2, 0.0) {\ttfamily rank3};

  % Vertical edges: S3 -- S1 and S3 -- S2
  \draw[draw=lineCol, line width=1.1pt] (2.2, 5.075) -- (s1.north)
    node[pos=0.18, left=4pt, eplbl] {ep6}
    node[pos=0.50, right=4pt, tierlbl] {(a)}
    node[pos=0.82, left=4pt, eplbl] {ep5};

  \draw[draw=lineCol, line width=1.1pt] (8.0, 5.075) -- (s2.north)
    node[pos=0.18, right=4pt, eplbl] {ep12}
    node[pos=0.82, right=4pt, eplbl] {ep11};

  % Vertical edges: S1 -- rank0, rank1
  \draw[draw=lineCol, line width=1.1pt] (1.0, 2.275) -- (r0.north)
    node[pos=0.18, left=4pt, eplbl] {ep2}
    node[pos=0.50, right=4pt, tierlbl] {(b)}
    node[pos=0.82, left=4pt, eplbl] {ep1};

  \draw[draw=lineCol, line width=1.1pt] (3.4, 2.275) -- (r1.north)
    node[pos=0.18, right=4pt, eplbl] {ep4}
    node[pos=0.82, right=4pt, eplbl] {ep3};

  % Vertical edges: S2 -- rank2, rank3
  \draw[draw=lineCol, line width=1.1pt] (6.8, 2.275) -- (r2.north)
    node[pos=0.18, left=4pt, eplbl] {ep8}
    node[pos=0.82, left=4pt, eplbl] {ep7};

  \draw[draw=lineCol, line width=1.1pt] (9.2, 2.275) -- (r3.north)
    node[pos=0.18, right=4pt, eplbl] {ep10}
    node[pos=0.82, right=4pt, eplbl] {ep9};

  % Right-side tier callouts (1), (2), (3)
  \draw[dotline] (8.85, 5.5) -- (10.95, 5.5);
  \node[tierlbl, anchor=west] at (11.05, 5.5) {(1)};

  \draw[dotline] (9.85, 2.7) -- (10.95, 2.7);
  \node[tierlbl, anchor=west] at (11.05, 2.7) {(2)};

  \draw[dotline] (10.15, 0.0) -- (10.95, 0.0);
  \node[tierlbl, anchor=west] at (11.05, 0.0) {(3)};

  % Subtle bottom legend
  \node[font=\sffamily\footnotesize, text=mutedCol, align=center] at (5.5, -1.05)
    {上行（叶\,$\rightarrow$\,根）：随路聚合（AllReduce / Reduce）\qquad 下行（根\,$\rightarrow$\,叶）：随路复制（AllReduce / Broadcast）};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 2 的等宽原图</summary>

```text
   ┌───────────────────────────────────┐
   │             S3 (root)             │     ............... (1)
   └────┬─────────────────────────┬────┘
    ep6 │                         │ ep12
        │ (a)                     │
    ep5 │                         │ ep11
 ┌──────┴──────┐           ┌──────┴──────┐
 │      S1     │           │      S2     │   ............... (2)
 └──┬───────┬──┘           └──┬───────┬──┘
ep2 │       │ ep4         ep8 │       │ ep10
    │  (b)  │                 │       │
ep1 │       │ ep3         ep7 │       │ ep9
 ┌──┴──┐ ┌──┴──┐           ┌──┴──┐ ┌──┴──┐
 │rank0│ │rank1│           │rank2│ │rank3│   ............... (3)
 └─────┘ └─────┘           └─────┘ └─────┘
```

</details>

- **(1)** 根交换机（图顶部）
- **(2)** 叶交换机（聚合/复制点）
- **(3)** rank0..3 = 应用进程（叶节点，图底部）
- **(a)** 一条边（Edge）`<ep5, ep6>`：可跨多条物理链路；边上每个方向的数据分组各构成一条流（Flow），即下行 flow 与上行 flow 共用同一条边
- **(b)** 一条边 `<ep1, ep2>`：主机侧端点 ep1 与叶交换机侧端点 ep2 成对

端点（Endpoint）编号：同一条边的两个端点成对出现 —— ep1-ep2、ep3-ep4、ep5-ep6、ep7-ep8、ep9-ep10、ep11-ep12；奇数端在子节点侧，偶数端在父节点侧

每个端点由 `<IP, QP>` 定位，并同时持有发送状态（`send_state`）与接收状态（`recv_state`）

下行（根→叶，图中自上而下）：随路复制 —— AllReduce 结果 / Broadcast 数据方向

上行（叶→根，图中自下而上）：随路聚合 —— AllReduce/Reduce 数据方向

本标准在网计算部分支持以下六种通信模式（原语），其中前三种为基础原语，后三种由基础原语派生（见[第 8 节](#8-派生原语)）：

| 原语 | 语义 | 数据路由 |
| --- | --- | --- |
| AllReduce | 各成员的向量数据规约后，结果分发给全体成员 | 数据自叶向根随路聚合，结果自根向叶随路复制 |
| Reduce | 各发送成员的向量数据规约后，结果仅交付指定接收成员 | 数据自发送者向接收者随路聚合；ACK 反向广播 |
| Broadcast | 发送成员的数据复制给全体接收成员 | 数据自发送者沿树复制；ACK 随路聚合 |
| Barrier | 成员阻塞同步，最后一个成员调用后全体退出阻塞 | = 空载荷 AllReduce |
| ReduceScatter | 全体向量规约后切分为等长子向量，每成员收到一个子向量 | = 多个 Reduce 顺序执行 |
| AllGather | 全体向量拼接为结果向量，结果向量发送给每个成员 | = 多个 Broadcast 顺序执行 |

### 2.3 用户编程接口

```c
int init_group(group_id, ranks)
int close_group(group_id)
int AllReduce(group_id, src_addr, dst_addr, size, type, operator)
int Reduce(group_id, src_addr, dst_addr, size, type, operator, recv_rank)
int Broadcast(group_id, src_addr, dst_addr, size, send_rank)
int Barrier(group_id, rank_id)
int ReduceScatter(group_id, src_addr, dst_addr, size, type, operator)
int AllGather(group_id, src_addr, dst_addr, size)
```

- `init_group`：初始化通信组。经控制器计算通信组路由与资源分配并配置交换机（见[《控制平面（集群）》](02-cluster-control.md)）。
- `close_group`：关闭通信组。经控制器删除通信组相关的路由与资源配置规则。
- `type` 支持的数据类型：`FP32`、`FP16`、`BF16`、`FP8`（明确区分 E4M3FN 与 E5M2）、`INT32`（及实现可选的 `INT16`/`INT8`）；逐值线编码和载荷字节序见 [3.1 节](#31-报文格式) DataType 编码表。
- `operator` 支持的规约算子：`sum`、`min`、`max`。
- 合法 `(type, operator)` 组合由交换机能力上报、控制平面取交集。仅支持整型的芯片，CommLib 与控制平面 **SHOULD** 协商定标/量化方案，否则控制平面 **MUST** 拒绝该组创建。
- 浮点规约默认非可复现（按抵达顺序累加）。若需可复现（确定性加法顺序），IncEngine **MUST** 先缓存数据、待扇入满后按固定顺序相加，空间开销增大（见 [9.4 节](#94-空间开销)）。

### 2.4 数据平面多态模式

同一聚合树抽象由三种交换机实现模式承载，实现方按硬件能力择一或多支持，并可沿“简单 → 复杂”路径演进：

**连接模式与处理粒度**

| 模式 | 名称 | 处理粒度 |
| --- | --- | --- |
| Mode-I | 连接终结（Connection Terminated） | 消息（`M×U`） |
| Mode-II | 连接转换（Connection Translated） | 包（MTU） |
| Mode-III | 连接增强（Connection Augmented） | 包（MTU） |

**可靠性与状态**

| 模式 | 可靠性归属 | 关键状态 |
| --- | --- | --- |
| Mode-I | 交换机终结 RoCE 连接，作为应用层参数服务器（PS）维护完整传输态、去重、ACK、消息重组 | 每连接 RoCE 传输态；接收缓冲池 `RecvPool`；消息聚合器 `AggMsg[N_m]`+`degree[N_m]`；广播缓冲 `BcastMsg[N_m]` |
| Mode-II | 端到端：交换机仅改写转发，依赖端侧 RoCE 重传；ACK 在反向路径反射/聚合 | `payload[N]`、`degree[N]`、每端点 `arrived[N]` |
| Mode-III | 逐跳重传；引入管道（Pipe）抽象管理就绪与窗口 | Pipe：`payload[N]`、`degree[N]`、`psnStart`；每端点 `epsn`、`lastAcked`、`maxPsnSent` |

> 注：多态设计允许同一厂商从简单模式向复杂模式演进（复用模块）；由于工作流程不同，不同模式之间不可互操作——同一通信组内的所有交换机 **MUST** 运行同一模式。Mode-II 中，上行数据经查重/聚合，满扇入后复制、改写、转发；Mode-III 在此之上增加 ReceiveAck / SendAck / Retransmission 模块； Mode-I 将上述替换为完整协议栈（消息重组 + 连接管理 + 重传）。

IncEngine 被模块化为独立功能模块，运行时模块以当前报文头部检索通信组状态并执行逻辑；以不同方式组合模块即构成不同模式：

- 状态检索与路由模块：`LookupTable`、`TranslateHeader`、`Forward`；
- 流传输模块：`ReceiveAck`、`SendAck`、`Retransmission`；
- 数据（报文载荷）操作模块：`CheckDuplicate`、`AggregateData`、`RecycleBuffer`、`ReplicateData`；
- Mode-I 专用：`(De)packetization`（消息分组/重组）、`HandleAck`、`ConnectionMgmt`。

状态与上下文（Context）：一个通信组运行时涉及的全部状态集合称为该组的上下文。组在全集群逻辑上拥有全局上下文，物理上每台交换机仅须安装与其相关的本地上下文。交换机节点上的状态包括：(1) 路由状态——查询报文头部并决定输出端口的规则；(2) 传输状态——每端点出向流的发送状态与入向流的接收状态；(3) 计算状态——暂存中间结果的缓冲区。三类状态均由聚合树抽象中的端点进行描述与检索。

[返回目录](#目录)

## 3 数据结构

ETH+ 数据平面不引入私有 INC 头，全部语义承载于标准 RoCEv2 报文（区别于 SHARP 的自定义头部和 NetReduce 的 CPU 前置头部方案）。INC 语义通过 (1) 三元组识别通信组、(2) `Send with Immediate` 的 32-bit 立即数承载控制信息、(3) BTH 字段（OpCode、PSN、Dest-QP）表达。

### 3.1 报文格式

#### 图 3 RoCEv2 报文承载结构

按报文字段的先后顺序阅读。字段框的大小不表示位宽。

[![第 1 册图 3 · RoCEv2 字段顺序](../assets/figures/inc-1-03.svg)](../assets/figures/inc-1-03.svg)

[放大查看图 3（SVG）](../assets/figures/inc-1-03.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 3 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  \tikzset{
    pkt/.style={draw=boxStroke, fill=boxFill, line width=0.95pt, minimum height=1.55cm, align=center, anchor=west, inner sep=4pt, font=\sffamily\small}
  }
  \node[pkt, minimum width=1.55cm] (eth) at (0, 0) {Eth\\Hdr};
  \node[pkt, minimum width=2.05cm] (ip) at (eth.east) {IPv4 Hdr\\{\footnotesize\ttfamily SIP / DIP}};
  \node[pkt, minimum width=2.05cm] (udp) at (ip.east) {UDP\\{\footnotesize\ttfamily dport=4791}};
  \node[pkt, minimum width=1.3cm] (bth) at (udp.east) {BTH};
  \node[pkt, fill=ctrlFill, draw=ctrlStroke, text=ctrlText, minimum width=2.35cm, line width=1.1pt] (imm) at (bth.east) {\textbf{[ImmDt 4B]}\\{\footnotesize 仅控制分组}};
  \node[pkt, fill=dataFill, draw=dataStroke, text=dataText, minimum width=2.55cm, line width=1.1pt] (pay) at (imm.east) {\textbf{Payload}\\{\footnotesize\ttfamily = MTU}};
  \node[pkt, minimum width=1.45cm] (icrc) at (pay.east) {ICRC};

  % (2) shallower, (1) deeper -> ZERO crossing!
  \draw[solidarr, <-, draw=dataStroke] ($(pay.south)+(0,-0.08)$) -- ($(pay.south)+(0,-0.82)$) -- ++(0.6,0)
    node[anchor=west, font=\sffamily\footnotesize, text=dataText] {(2) Payload：聚合 / 复制对象（数据分组载荷，精准一个 MTU）};
  \draw[solidarr, <-, draw=ctrlStroke] ($(imm.south)+(0,-0.08)$) -- ($(imm.south)+(0,-1.52)$) -- ++(0.6,0)
    node[anchor=west, font=\sffamily\footnotesize, text=ctrlText] {(1) ImmDt：仅控制分组携带（32 位立即数）};

  % Summary line on bottom-left
  \node[anchor=west, font=\sffamily\footnotesize, text=mutedCol, align=left] at (0, -1.25)
    {通信组识别三元组：{\ttfamily (SIP, DIP, Dest-QP)}\\随路传输与寻址：{\ttfamily BTH.OpCode / BTH.PSN / BTH.Dest-QP}};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 3 的等宽原图</summary>

```text
┌────────┬────────┬──────────┬─────┬──────────────┬─────────┬──────┐
│ Eth    │ IPv4   │ UDP      │ BTH │ [ImmDt 4B]   │ Payload │ ICRC │
│ Hdr    │ Hdr    │ dport    │     │              │ = MTU   │      │
│        │ SIP/DIP│ = 4791   │     │              │         │      │
└────────┴────────┴──────────┴─────┴──────────────┴─────────┴──────┘
                                       ▲              ▲
                                       │              └──── (2)
                                       └──── (1)
```

</details>

- **(1)** ImmDt：仅控制分组携带（32 位立即数）
- **(2)** Payload：聚合/复制对象（数据分组载荷，精准一个 MTU）

通信组识别三元组：(SIP, DIP, Dest-QP)

随路传输与寻址：`BTH.OpCode` / `BTH.PSN`（全局 PSN）/ `BTH.Dest`-QP

数据分组的 Payload **MUST** 为精准的一个 MTU：聚合槽寻址（`idx = PSN % N`）以 MTU 为粒度、按 MTU 边界对齐，一个 PSN 恰对应一个聚合槽；长度不足一个 MTU 的尾部数据分组 **MUST** 由发送侧填充至 MTU 边界（regular collective 中各 rank 的消息长度一致，填充位置相同，填充元素只与填充元素聚合；接收侧 CommLib 按实际数据长度——见 [3.1 节](#31-报文格式) Data Length——截取，填充部分丢弃）。控制分组不参与聚合寻址，不受此约束。

#### 通信组识别与 BTH 关键字段

| 字段 | 位宽 | 含义 / 取值 |
| --- | --- | --- |
| `IPv4.SIP / DIP` | 32b / 32b | 与 `Dest-QP` 共同组成三元组 `(SIP, DIP, Dest-QP)`，交换机据此匹配通信组与当前操作上下文。 |
| `UDP.dport` | 16b | RoCEv2 固定 =`4791`。 |
| `BTH.OpCode` | 8b | RoCE 操作码：`SEND Only with Immediate(5)`=控制分组；`SEND(0/1/2/4)`=数据；`Acknowledge(17)`=ACK/NAK。用于流分类。 |
| `BTH.Dest-QP` | 24b | 目的 QP；转发时由 `TranslateHeader` 改写为下一跳端点 QP。 |
| `BTH.PSN` | 24b | 线上 PSN。换算偏移并展开回绕后以逻辑 PSN 寻址 `idx = PSN % N`；叶交换机经 send/recv offset 在全局 PSN 与端侧本地 PSN 间转换。 |
| `BTH.AckReq` | 1b | RoCE 请求 ACK 标志，沿用标准语义。 |

ACK 与 NAK 共用确认操作码，须结合 AETH 综合征区分。下文的序列错误 NAK 携带下一期望 PSN，不代表已经接收该序号的数据。

通信组在查询表内被赋予一个全局组标识（控制平面注入），用于压缩后续各表表项。该标识与控制/交换机两规范中的 GID 对应。

#### 控制分组（控制信令）

控制分组是单包 `SEND Only with Immediate` 报文（交换机以其独特 RoCE OpCode 与其他 verbs 区分），在数据传输前发送，通知聚合树各节点本次原语类型、根节点与数据规模。控制信令与后续数据流水线化发送以隐藏时延；它兼作同步分组，保证网络中同一时刻至多存在一个原语的数据分组在处理，从而简化交换机状态。控制信息编码于 32-bit 立即数：

| 子字段 | 位宽 | 含义 / 取值 |
| --- | --- | --- |
| `Destination Rank` | 16b | AllReduce/Broadcast =`0xFFFF`；Reduce = 目的 rank 号。 |
| `Primitive` | 2b | `00`=AllReduce, `01`=Reduce, `10`=Broadcast。 |
| `Operator` | 2b | `00`=BARRIER（空载荷）, `01`=SUM, `10`=MAX, `11`=MIN。 |
| `Data Type` | 4b | 采用本节 DataType 编码表；4 位编码与数据类型一一对应，不直接复用实现库枚举。 |
| `Reserved` | 8b | 预留，可用于拥塞控制/扩展字段。 |

DataType 编码表（本规范 v1.2 定义，编码占 ImmDt 的 4 位 Data Type 字段）：

| 编码 | 类型 / 元素字节数 | 载荷表示 |
| --- | --- | --- |
| `0x0` | FP32 / 4 | IEEE 754 binary32 |
| `0x1` | FP16 / 2 | IEEE 754 binary16 |
| `0x2` | BF16 / 2 | 1 位符号、8 位指数、7 位尾数；指数偏置 127 |
| `0x3` | FP8 E4M3FN / 1 | 1 位符号、4 位指数、3 位尾数；指数偏置 7；无无穷值，保留 NaN |
| `0x4` | FP8 E5M2 / 1 | 1 位符号、5 位指数、2 位尾数；指数偏置 15；支持无穷值和 NaN |
| `0x5` | INT32 / 4 | 32 位有符号二进制补码 |
| `0x6` | INT16 / 2 | 16 位有符号二进制补码；实现可选 |
| `0x7` | INT8 / 1 | 8 位有符号二进制补码；实现可选 |
| `0x8`–`0xF` | 保留 | 发送端 **MUST NOT** 使用；接收端不得解释为任一已定义类型 |

载荷字节序：每个多字节元素按网络字节序（大端）发送，元素在缓冲区中的顺序不变；浮点数按上述格式的原始位模式序列化，整型按补码序列化。CommLib 负责本机内存表示与线表示之间的转换，**MUST NOT** 因主机为小端而直接发送本机字节序。数据分组载荷长度（MTU）及最后一包的有效数据字节数（由 Tail Bytes 确定）**MUST** 是元素字节数的整数倍；Data Length 仍以 MTU 为单位，MTU 填充遵循本节已有约束。

FP8 格式：E4M3FN 的指数偏置为 7，`0x7F` / `0xFF` 为 NaN，不表示无穷；E5M2 的指数偏置为 15，全 1 指数且尾数为 0 表示无穷、尾数非 0 表示 NaN。两种编码均不代表 FNUZ 格式，也不携带量化比例或缩放因子。FP8 位表示说明参见 <https://onnx.ai/onnx/technical/float8.html>；本表 4 位编号由本规范定义，不采用 ONNX 的类型编号。

能力与异常：建组时 **MUST** 为各成员选择同一种已定义且均支持的数据类型；FP8 **MUST** 明确到 E4M3FN 或 E5M2，禁止以未区分的“FP8”完成协商。保留值、未知值、能力不支持或与组配置不一致的 DataType **MUST** 被拒绝，不得静默回退或按其他类型聚合；数据面发现此类控制分组时不安装其调用状态，并按既有异常通道报告。控制面、主机与交换机实现均 **MUST** 按本表转换其内部枚举。

控制分组在 32 位立即数中携带调用参数，在载荷区携带下表所列的控制字段。数据分组的载荷承载参与聚合的数据。

| 载荷字段 | 位宽 | 含义 / 取值 |
| --- | --- | --- |
| `Data Length` | 32b | 本次原语后续数据的总长度，以 MTU 为单位（即数据分组个数）。 |
| `Tail Bytes` | 16b | 最后一个数据分组的有效字节数（接收侧截取填充用，见 [3.1 节](#31-报文格式)）；整分组时 = MTU。 |
| （预留） | — | 载荷区其余部分预留，供后续扩展。 |

交换机结合 `(Destination Rank, Primitive, Operator)`、入端点和预装规则确定本次操作与出端口。Broadcast 的 `0xFFFF` 不标识源 rank，转发需结合入向路径与调用上下文。交换机依据控制分组的 `PSN` 与 `Data Length` 推算后续数据分组的合法 PSN 范围 `[ctrl.PSN + 1, ctrl.PSN + Data Length]`（在展开的逻辑序号空间内计算，见 [6.6 节](#66-算法规范性伪代码)）——范围之外的数据分组 **MUST** 丢弃。控制分组路由与 AllReduce 相同（沿树向根聚合再广播），其作用是排空上一原语的残留重传分组并对齐各节点序列号。若控制分组丢失，交换机 **MUST** 拒绝处理后续数据分组直至其重传到达；协议安全性由上述合法 PSN 范围保证。

### 3.2 交换机查询表

报文进入交换机后先经 `LookupTable`，返回 `(ctx, ep, class, fanin, outs)`，即：上下文、入端点、流类别、扇入度、出端点集合。未匹配表项的报文不属于在网计算流量，由交换机默认转发逻辑处理。

本节只规定查询表的统一结构与字段语义，三个基本原语如何用这些字段表达路由见 [4.2 节](#42-通信组初始化与销毁)；由于 Mode-II 与 Mode-III 的流类别划分不同（前者区分上/下行数据并反射 ACK，后者数据统一为 DATA 类、ACK 由本节点消费），具体表项分类与示例随各自小节给出：Mode-II 见 [6.2 节](#62-状态与查询表)，Mode-III 见 [7.3 节](#73-状态与查询表)；Mode-I 终结连接、按标准 RoCE 五元组匹配，见 [5.2 节](#52-数据结构rdma-缓冲管理)。

**查询表表项的统一结构**：

| 字段 | 语义 |
| --- | --- |
| 头部匹配字段 | 报文头部的匹配条件：`(SIP, DIP, Dest-QP)` 三元组（标识入端点所在流）与 `BTH.OpCode`（区分控制/数据/ACK）。 |
| 调用 | 当前操作上下文 `(Primitive, Operator)`，由先行控制分组设定。Reduce 还须依据目的 rank 选择相应的路由，Broadcast 按入向路径确定复制集合（[3.1 节](#31-报文格式)）。 |
| 类别（class） | 该流的处理类别，驱动模块流水线走向。取值全集：`CTRL`、`UP_DATA`、`DOWN_DATA`、`DATA`、`ACK`、`NAK`；各模式使用其子集。 |
| 状态 | 该报文关联的本地上下文与入端点 `(ctx, ep)`，据此检索传输/计算状态（[2.4 节](#24-数据平面多态模式)）。 |
| 扇入（fanin） | 聚合完成判定阈值；非聚合类流为空。 |
| 出端点（outs） | 处理完成后的下一跳端点集合（含改写头部所需连接信息与出端口）；ACK 反射/消费时按模式取值。 |

[返回目录](#目录)

## 4 整体工作流程

系统整体工作流程分四个阶段：系统初始化、通信组初始化、集合通信调用、通信组销毁。

### 4.1 系统初始化

1. 主机启动 CommLib 守护进程，交换机使能 IncEngine；
2. 所有实例向 IncManager 报告本地状态（设备能力、端口状态、可用片上 SRAM 等）；
3. IncManager 构建全局拓扑并管理资源（详见[《控制平面（集群）》](02-cluster-control.md)）。

### 4.2 通信组初始化与销毁

应用调用 `init_group` 时：

1. 每个主机端点的 CommLib 在入组前本地创建 QP，并通过 CommunicatorJoin 向 IncManager 上报 `<IP, QP>`。
2. IncManager 计算逻辑聚合树并将其映射到物理网络。它沿用主机上报的 QP，仅为交换机虚拟端点分配 QP 号，并校验各端点的 `<IP, QP>` 全局唯一。
3. IncManager 为全部 2N+1 种流量模式预计算规则，并为 RoCE 数据报文和 ACK 报文配置转发。N 为组内成员数，流量模式包括 N 个 Reduce、N 个 Broadcast 和 1 个 AllReduce。
4. IncManager 下发配置。主机侧 CommLib 接收流信息，并按配置连接相邻交换机端点（按模式为真连接或伪连接）。交换机侧 IncAgent 将本地路由状态安装到 IncEngine。
5. Mode-II 与 Mode-III 要求所有网卡端点初始化为相同 PSN（可经 `ibv_modify_qp()` 设定）——二者的聚合槽寻址均依赖全组 PSN 对齐。

> 注：数据通道全部采用双边 Send/Recv verbs（[4.4 节](#44-协议栈与网卡行为)），其报文头部（BTH+ImmDt）不携带 `VA/rkey`（携带这两个字段的 RETH 头仅出现于单边 RDMA WRITE/READ），接收缓冲由接收端预投递的 Recv WR 决定，故组初始化无需分发 RDMA MR 地址与 rkey。

应用调用 `close_group`（DestroyGroup）时，IncManager 指示各 IncAgent 删除本地状态与转发规则，随后释放该组的资源预留。

查询表中的头部匹配、调用和出端点字段共同确定原语在单台交换机上的路由（见[第 3.2 节](#32-交换机查询表)）。头部匹配字段标识流及入端点，调用字段指定原语和算子，出端点字段指定处理后的下一跳。三个基本原语的路由差异在于上行是否聚合，以及下行结果发送给哪些端点。

#### 图 4 三个基本原语在一台叶交换机上的路由（拓扑与端点编号同图2）

拓扑同[图 2](#图-2-聚合树边端点ep1ep12与数据流向示例)：叶交换机 S1 的子端点 ep2、ep4 分别接 rank0、rank1，父端点 ep5 接根交换机 S3 的 ep6。

图中列出下表六条匹配记录对应的数据路径。ACK 处理见 [6.2 节](#62-状态与查询表)和 [7.3 节](#73-状态与查询表)。

[![第 1 册图 4 · 三种原语的叶节点路由](../assets/figures/inc-1-04.svg)](../assets/figures/inc-1-04.svg)

[放大查看图 4（SVG）](../assets/figures/inc-1-04.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 4 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
  epnode/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.85pt, font=\ttfamily\footnotesize, text=textCol, minimum width=0.86cm, minimum height=0.48cm, inner sep=2pt},
  aggbadge/.style={regular polygon, regular polygon sides=3, draw=dataStroke, fill=dataStroke, inner sep=0pt, minimum size=0.38cm},
  subhdr/.style={font=\sffamily\footnotesize, text=mutedCol},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % ==================== Panel (a) AllReduce ====================
  \draw[grpbox] (0.0, -0.15) rectangle (4.5, 4.75);
  \node[font=\sffamily\footnotesize\bfseries, text=ctrlText] at (2.25, 4.42) {(a) AllReduce};
  \draw[draw=grpStroke!65, line width=0.6pt] (0.2, 4.10) -- (4.3, 4.10);

  % (a) Top sub-area: uplink aggregate
  \node[subhdr] at (2.25, 3.74) {上行数据，聚合后向根送};
  \node[epnode] (a_ep2_u) at (0.72, 3.18) {ep2};
  \node[epnode] (a_ep4_u) at (0.72, 2.38) {ep4};
  \node[aggbadge] (a_tri) at (2.38, 2.78) {};
  \node[epnode] (a_ep5_u) at (3.78, 2.78) {ep5};
  \draw[draw=lineCol, line width=0.95pt] (a_ep2_u.east) -- (1.60, 3.18) -- (1.60, 2.38) -- (a_ep4_u.east);
  \draw[draw=lineCol, line width=0.95pt] (1.60, 2.78) -- (a_tri.west);
  \draw[solidarr] (a_tri.east) -- (a_ep5_u.west);

  % (a) Divider
  \draw[dotline] (0.25, 1.98) -- (4.25, 1.98);

  % (a) Bottom sub-area: downlink replicate
  \node[subhdr] at (2.25, 1.62) {下行数据，复制到其他端点};
  \node[epnode] (a_ep2_d) at (0.72, 1.06) {ep2};
  \node[epnode] (a_ep4_d) at (0.72, 0.26) {ep4};
  \node[epnode] (a_ep5_d) at (3.78, 0.66) {ep5};
  \draw[draw=lineCol, line width=0.95pt] (a_ep5_d.west) -- (2.05, 0.66);
  \fill[lineCol] (2.05, 0.66) circle (1.5pt);
  \draw[solidarr] (2.05, 0.66) |- (a_ep2_d.east);
  \draw[solidarr] (2.05, 0.66) |- (a_ep4_d.east);

  % ==================== Panel (b) Reduce ====================
  \draw[grpbox] (4.9, -0.15) rectangle (9.4, 4.75);
  \node[font=\sffamily\footnotesize\bfseries, text=ctrlText] at (7.15, 4.42) {(b) Reduce（dst = rank0）};
  \draw[draw=grpStroke!65, line width=0.6pt] (5.1, 4.10) -- (9.2, 4.10);

  % (b) Top sub-area: uplink aggregate
  \node[subhdr] at (7.15, 3.74) {上行数据，聚合后向 dst 送};
  \node[epnode] (b_ep2_u) at (5.62, 3.18) {ep2};
  \node[epnode] (b_ep4_u) at (5.62, 2.38) {ep4};
  \node[aggbadge] (b_tri) at (7.28, 2.78) {};
  \node[epnode] (b_ep5_u) at (8.68, 2.78) {ep5};
  \draw[draw=lineCol, line width=0.95pt] (b_ep2_u.east) -- (6.50, 3.18) -- (6.50, 2.38) -- (b_ep4_u.east);
  \draw[draw=lineCol, line width=0.95pt] (6.50, 2.78) -- (b_tri.west);
  \draw[solidarr] (b_tri.east) -- (b_ep5_u.west);

  % (b) Divider
  \draw[dotline] (5.15, 1.98) -- (9.15, 1.98);

  % (b) Bottom sub-area: no downlink data
  \node[font=\sffamily\footnotesize, text=mutedCol, align=center] at (7.15, 0.92)
    {下行无数据，ACK 略去\\[4pt]{\scriptsize ACK 处理见第 6.2、7.3 节}};

  % ==================== Panel (c) Broadcast ====================
  \draw[grpbox] (9.8, -0.15) rectangle (14.3, 4.75);
  \node[font=\sffamily\footnotesize\bfseries, text=ctrlText] at (12.05, 4.42) {(c) Broadcast（src = rank0）};
  \draw[draw=grpStroke!65, line width=0.6pt] (10.0, 4.10) -- (14.1, 4.10);

  % (c) Top sub-area: replicate directly (no aggregation triangle)
  \node[subhdr] at (12.05, 3.74) {上行数据，复制到其他端点};
  \node[epnode] (c_ep2_u) at (10.52, 3.18) {ep2};
  \node[epnode] (c_ep4_u) at (10.52, 2.38) {ep4};
  \node[epnode] (c_ep5_u) at (13.58, 2.78) {ep5};
  \draw[draw=lineCol, line width=0.95pt] (c_ep2_u.east) -- (11.88, 3.18) -- (11.88, 2.78);
  \fill[lineCol] (11.88, 2.78) circle (1.5pt);
  \draw[solidarr] (11.88, 2.78) -- (c_ep5_u.west);
  \draw[solidarr] (11.88, 2.78) |- (c_ep4_u.east);

  % (c) Divider
  \draw[dotline] (10.05, 1.98) -- (14.05, 1.98);

  % (c) Bottom sub-area: no downlink data
  \node[font=\sffamily\footnotesize, text=mutedCol, align=center] at (12.05, 0.92)
    {下行无数据，ACK 略去\\[4pt]{\scriptsize ACK 处理见第 6.2、7.3 节}};

  % ==================== Bottom legend ====================
  \node[aggbadge, minimum size=0.30cm] (leg_tri) at (3.25, -0.72) {};
  \node[anchor=west, font=\sffamily\footnotesize, text=mutedCol] at (3.52, -0.72)
    {= 聚合点（等齐 fanin 个入向报文后产生一个出向报文）};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 4 的等宽原图</summary>

```text
(a) AllReduce                (b) Reduce（dst = rank0）      (c) Broadcast（src = rank0）

上行数据，聚合后向根送         上行数据，聚合后向 dst 送       上行数据，复制到其他端点
 ep2 ──┐                       ep2 ──┐                         ep2 ───┐
       ├── ▲ ──► ep5                 ├── ▲ ──► ep5                    ├────► ep5
 ep4 ──┘                       ep4 ──┘                         ep4 ◄──┘

下行数据，复制到其他端点       下行无数据，ACK略去             下行无数据，ACK略去
 ep2 ◄───┐                   ACK处理见第6.2、7.3节           ACK处理见第6.2、7.3节
         ├───── ep5
 ep4 ◄───┘
```

</details>

▲ = 聚合点（等齐 fanin 个入向报文后才产生一个出向报文）

三者的头部匹配字段相同，区分它们的是“调用”字段；出端点集合由控制平面在组初始化时预装

据此，叶交换机 S1 的查询表在三个原语下的表项如下（`ep1→ep2` 表示"由 ep1 发出、在本机由 ep2 收下"的流；`*` 表示算子任意）：

| 序号 | 头部匹配字段 | 调用 | 出端点 |
| --- | --- | --- | --- |
| 1 | ep1→ep2 | AllReduce,\* | {ep5} |
| 2 | ep3→ep4 | AllReduce,\* | {ep5} |
| 3 | ep6→ep5 | AllReduce,\* | {ep2, ep4} |
| 4 | ep1→ep2 | Reduce,rank0 | {ep5} |
| 5 | ep3→ep4 | Reduce,rank0 | {ep5} |
| 6 | ep1→ep2 | Broadcast,rank0 | {ep4, ep5} |

**三条规律**：

1. 上行的扇入区分了聚合与透传。AllReduce 与 Reduce 的上行扇入等于本机子端点数（本例为 2），报文要等齐才向父端点上送；Broadcast 的上行扇入为 1，源端点的报文直接透传，途中不做规约。
2. 下行的出端点集合区分了复制与单播。AllReduce 与 Broadcast 的下行出端点是全部子端点，做随路复制；Reduce 的下行只有通往目的 rank 的那一个子端点，其余子端点在本原语下没有下行流。
3. 调用字段是表项的区分键。同一条物理流（同一组头部匹配字段）在不同原语下有不同的扇入与出端点，因此表项以 (头部匹配字段, 调用) 联合区分；调用由先行控制分组设定（[3.1 节](#31-报文格式)），报文自身不携带原语标识。

控制平面在组初始化时为全部 `2N+1` 种流量模式（`N` 个成员：`N` 个 Reduce + `N` 个 Broadcast + 1 个 AllReduce）一次性预装表项，运行时不再逐次下发；本例只列出 AllReduce、`Reduce(dst=rank0)`、`Broadcast(src=rank0)` 三种作为示例。ACK 类表项按模式另行给出（Mode-II 见 [6.2 节](#62-状态与查询表)，Mode-III 见 [7.3 节](#73-状态与查询表)）。

### 4.3 集合通信调用总流程

原语调用执行五步管线（控制信令先行，见 [3.1 节](#31-报文格式)）：

1. 切分与流控：CommLib 将张量切分为消息并施加应用层窗口流控，防止交换机缓冲溢出；
2. 标准传输：商用网卡将消息封装为 RoCE 报文发往 IncEngine；
3. 交换机处理：IncEngine 执行聚合、复制或转发；经先行控制分组识别本次集合通信设置，用预配置规则沿聚合树路由报文；
4. 可靠接收：接收侧网卡重组报文并经工作完成事件（WC）通知 CommLib；RoCE ACK/NAK 报文由反向路径上的 IncEngine 处理以管理状态释放（见第 [5](#5-交换机连接终结模式mode-i)–[7](#7-交换机连接增强模式mode-iii) 节）；
5. 完成：CommLib 组装结果并将控制权返回应用。

### 4.4 协议栈与网卡行为

CommLib 窗口流控：采用配对 Send-Recv verbs 做消息粒度流控——单边 Write 不产生确认“结果就绪”的 WC 信号，故不采用。流控通过将 RoCE 未完成 WR 数设为 `W` 个消息实现（`W` 为系统参数窗口长度）。

#### 图 5 CommLib 滑动窗口流控（AllReduce）

[![第 1 册图 5 · 滑动窗口与完成通知](../assets/figures/inc-1-05.svg)](../assets/figures/inc-1-05.svg)

[放大查看图 5（SVG）](../assets/figures/inc-1-05.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 5 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % Send Buffer
  \node[font=\sffamily\small\bfseries, text=textCol] at (2.25, 4.15) {Send Buffer};
  \foreach \i in {0,1,2} {
    \draw[draw=ctrlStroke, fill=ctrlFill, line width=0.95pt] (\i*0.9, 3.1) rectangle (\i*0.9+0.9, 3.8);
    \node[font=\ttfamily\small, text=ctrlText] at (\i*0.9+0.45, 3.45) {msg};
  }
  \foreach \i in {3,4} {
    \draw[draw=boxStroke, fill=boxFill, line width=0.85pt] (\i*0.9, 3.1) rectangle (\i*0.9+0.9, 3.8);
    \node[font=\ttfamily\small, text=mutedCol] at (\i*0.9+0.45, 3.45) {msg};
  }
  \draw[decorate, decoration={brace, amplitude=5pt, mirror}, draw=ctrlStroke, line width=0.95pt]
    (0.05, 2.95) -- (2.65, 2.95) node[midway, below=6pt, font=\sffamily\footnotesize\bfseries, text=ctrlText] (win) {Window (W msgs)};

  % Receive Buffer
  \node[font=\sffamily\small\bfseries, text=textCol] at (8.55, 4.15) {Receive Buffer};
  \foreach \i in {0,1,2} {
    \draw[draw=dataStroke, fill=dataFill, line width=0.95pt] (6.3+\i*0.9, 3.1) rectangle (6.3+\i*0.9+0.9, 3.8);
    \node[font=\ttfamily\small, text=dataText] at (6.3+\i*0.9+0.45, 3.45) {msg};
  }
  \foreach \i in {3,4} {
    \draw[draw=boxStroke, fill=boxFill, line width=0.85pt] (6.3+\i*0.9, 3.1) rectangle (6.3+\i*0.9+0.9, 3.8);
    \node[font=\ttfamily\small, text=mutedCol] at (6.3+\i*0.9+0.45, 3.45) {msg};
  }
  \draw[decorate, decoration={brace, amplitude=5pt, mirror}, draw=dataStroke, line width=0.95pt]
    (6.35, 2.95) -- (8.95, 2.95) node[midway, below=6pt, font=\sffamily\footnotesize\bfseries, text=dataText] (rwr) {recv WR posted};

  % RDMA QP wide box
  \node[ctrlbox, minimum width=10.8cm, minimum height=0.95cm, font=\sffamily\normalsize\bfseries] (qp) at (5.4, 0.75) {RDMA QP};

  % Arrows: Send WR down, Recv WC UP!
  \draw[solidarr, line width=1.1pt] (win.south) -- (1.35, 1.25) node[midway, right=4pt, font=\ttfamily\footnotesize] {send WR};
  \draw[solidarr, line width=1.1pt, draw=dataStroke] (7.65, 1.25) -- (rwr.south) node[midway, right=4pt, font=\ttfamily\footnotesize, text=dataText] {recv WC};

  % Bottom CQE annotations
  \node[anchor=north, font=\sffamily\footnotesize, text=ctrlText, align=center] at (2.4, 0.1)
    {{\ttfamily send-done CQE} \textbf{(1)}\\窗口后移，继续提交新消息};
  \node[anchor=north, font=\sffamily\footnotesize, text=dataText, align=center] at (8.4, 0.1)
    {{\ttfamily recv-done CQE} \textbf{(2)}\\将结果消息写入结果缓冲区};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 5 的等宽原图</summary>

```text
 Send Buffer                          Receive Buffer
┌────┬────┬────┬────┬────┐          ┌────┬────┬────┬────┬────┐
│msg │msg │msg │msg │msg │          │msg │msg │msg │msg │msg │
└────┴────┴────┴────┴────┘          └────┴────┴────┴────┴────┘
 └────────┬────────┘                 └────────┬────────┘
   Window (W msgs)                     recv WR posted
          │                                   ▲
          │ send WR                           │ recv WC
          ▼                                   │
┌───────────────────────────────────────────────────┐
│                    RDMA QP                        │
└───────────────────────────────────────────────────┘
      send-done CQE .... (1)         recv-done CQE .... (2)
```

</details>

- **(1)** 发送完成：窗口后移，继续提交新消息（滑动窗口）
- **(2)** 接收完成：将结果消息写入结果缓冲区（结果回填）

**工作流程（以 AllReduce 为例）**：

1. 进程调用 `AllReduce` 接口，将待传输和规约数据的起始地址、长度传给协议栈；
2. 协议栈将数据切分成若干消息，组织消息序列，并先发送控制分组；
3. 协议栈维护滑动窗口，对窗口内消息经 RDMA verbs 提交发送请求，发向通信组聚合树的本地 RDMA 连接 QP；
4. 协议栈监听 QP 完成队列：收到发送完成 CQE 时向后滑动窗口并继续发送新消息；收到接收完成 CQE 时将结果消息内容写入结果缓冲区；
5. 收到最后一个数据消息的发送完成 CQE 后停止发送；待最后一个结果消息的接收完成 CQE 处理完毕，原语调用结束并返回。

RDMA 网卡：南向为标准 RDMA Verbs 卸载。发送侧将消息切分为报文（每报文有自身 PSN）；接收侧将聚合结果报文写入注册内存，完成后提交接收完成 CQE；按标准 RoCE 语义生成 ACK/NAK。

与 RoCE 流量控制和拥塞控制的关系。 ETH+ 流控的含义是“保持在途数据量不超过交换机缓冲”。三种机制自上而下分层且相互独立：

1. ETH+ 应用层流控（本规范，窗口 `W`）；
2. RoCE 拥塞控制（如 DCQCN）；
3. RoCE 流量控制 / 无损二层（如 PFC、CBFC）。

运行时的实际流量速率、进度与在途量取三者的最小值/最慢者。该独立性对全部三种模式均成立。

[返回目录](#目录)

## 5 交换机连接终结模式（Mode-I）

### 5.1 概述与分层架构

Mode-I 面向可支持完整 RoCE 协议栈的高端交换机，提供“重量级”实现，核心思路是让交换机充当应用层参数服务器（Parameter Server, PS）：聚合树上的每条边是一条真实的 RoCE 可靠连接（RC），在交换机上被完整终结；可靠传输（校验、保序、去重、ACK/NAK、重传）全部由交换机内部的 RoCE 传输层完成，其上的应用层只对完整消息做聚合与广播——与主机侧参数服务器的软件结构一致，只是宿主换成了交换机。

#### 图 6 Mode-I 分层架构（应用层 PS + 每边一条被终结的 RoCE 连接）

查表键为 IP 与 QP，查表结果为对应的连接与上下文。传输层负责连接管理、确认处理和重传。

[![第 1 册图 6 · Mode-I 分层与连接](../assets/figures/inc-1-06.svg)](../assets/figures/inc-1-06.svg)

[放大查看图 6（SVG）](../assets/figures/inc-1-06.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 6 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % Outer Mode-I switch box
  \draw[grpbox, line width=1.1pt] (3.1, 0.2) rectangle (11.7, 5.55);
  \node[font=\sffamily\small\bfseries, text=textCol] at (7.4, 5.22) {Mode-I switch (PS node)};

  % APP layer (top)
  \node[font=\sffamily\footnotesize, text=dataText] at (7.4, 4.65) {APP layer (message granularity) · (3)};
  \node[databox, minimum width=2.7cm, minimum height=0.72cm] (agg) at (5.55, 3.85) {AggregateData};
  \node[databox, minimum width=2.7cm, minimum height=0.72cm] (rep) at (9.25, 3.85) {ReplicateData};
  \draw[solidarr, line width=1pt] (agg.east) -- (rep.west);

  % Transport layer (middle)
  \node[ctrlbox, minimum width=7.7cm, minimum height=1.25cm, align=center] (tr) at (7.4, 2.0)
    {\textbf{Transport layer: full RoCE stack · (4)}\\[3pt]{\footnotesize\ttfamily ConnectionMgmt \textbar\ HandleAck \textbar\ Retransmission}};

  % Up / Down loop between Transport and APP
  \draw[solidarr, line width=0.95pt] (4.0, 2.63) |- (agg.west);
  \draw[solidarr, line width=0.95pt] (rep.east) -| (10.8, 2.63);
  \node[anchor=west, font=\sffamily\scriptsize, text=mutedCol] at (4.08, 3.22) {消息重组};
  \node[anchor=east, font=\sffamily\scriptsize, text=mutedCol] at (10.72, 3.22) {提交消息};

  % LookupTable (bottom)
  \node[basebox, minimum width=7.7cm, minimum height=0.65cm, font=\ttfamily\footnotesize] (lt) at (7.4, 0.72)
    {LookupTable: <IP, QP> $\rightarrow$ connection / context};

  % Left external: (1) child connections
  \node[basebox, minimum width=2.2cm, minimum height=1.15cm, align=center] (ch) at (0.8, 2.0)
    {\textbf{(1) 子节点}\\[2pt]{\footnotesize RoCE $\times D$}};
  \draw[solidarr, line width=1pt] ($(ch.east)+(0, 0.25)$) -- ($(3.1, 2.25)$);
  \draw[solidarr, line width=1pt] ($(3.1, 1.75)$) -- ($(ch.east)+(0, -0.25)$);

  % Right external: (2) parent connection
  \node[basebox, minimum width=2.2cm, minimum height=1.15cm, align=center] (pa) at (14.0, 2.0)
    {\textbf{(2) 父节点}\\[2pt]{\footnotesize RoCE $\times 1$}};
  \draw[solidarr, line width=1pt] ($(11.7, 2.25)$) -- ($(pa.west)+(0, 0.25)$);
  \draw[solidarr, line width=1pt] ($(pa.west)+(0, -0.25)$) -- ($(11.7, 1.75)$);
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 6 的等宽原图</summary>

```text
              ┌─────────────── Mode-I switch (PS node) ───────────────┐
              │      APP layer (message granularity) .......... (3)   │
(1) ───────►  │         ┌─► AggregateData ─► ReplicateData ──┐        │ ───────► (2)
              │         │                                    │        │
(1) ◄───────  │         │                                    │        │ ◄─────── (2)
              │  ┌──────┴────────────────────────────────────▼────┐   │
              │  │  Transport layer: full RoCE stack ...... (4)   │   │
              │  │  ConnectionMgmt | HandleAck | Retransmission   │   │
              │  └────────────────────────────────────────────────┘   │
              │      LookupTable: <IP, QP> ─► connection/context      │
              └───────────────────────────────────────────────────────┘
```

</details>

- **(1)** 子节点方向：RoCE 连接 × D（每子节点一个 QP，被交换机终结）
- **(2)** 父节点方向：RoCE 连接 × 1（与父节点一个 QP）
- **(3)** 应用层（消息粒度）：消息重组、消息级聚合、结果复制 —— 计算
- **(4)** 传输层：完整 RoCE 栈（每连接独立），去重/保序/ACK/重传 —— 可靠性

模块组成：`ConnectionMgmt`（QP 生命周期）、`HandleAck`/`Retransmission`（传输层收发确认与重传）、`(De)packetization`（报文↔消息的分组/重组）、`AggregateData`、`ReplicateData`。处理粒度为消息（`M` 个 MTU）：须收齐整条消息方可聚合。

### 5.2 数据结构（RDMA 缓冲管理）

设本节点扇入度为 `FAN-IN`（子连接数），`N_m` 为消息槽数。单跳往返的带宽时延积为 `2BL` 字节。按每条消息 `M × U` 字节计，覆盖这一在途数据量需至少 `ceil(2BL / (M × U))` 个消息槽。

| 数据结构 | 关联 | 组成与用途 |
| --- | --- | --- |
| 连接上下文 | 每端点 | 一条 RC 连接的 QP 状态（ePSN、未确认报文队列、重传定时器等），由交换机 RoCE 栈维护，语义同标准 RoCE，本规范不重复定义。 |
| `recvPayload[FAN-IN][N_m]` | 每入端点 | 接收缓冲池：按本跳接收窗口预注册并预投递消息大小（`M×U` 字节）的 Recv WR；消息重组由传输层完成，应用层以 Recv 完成事件取得整条消息；仅在缓冲不再被引用时重新投递。 |
| `aggPayload[N_m]`、`aggDegree[N_m]` | 每上下文 | 消息聚合器：`N_m` 个消息粒度聚合槽（每槽 `M×U` 字节），槽下标 k = 消息序号 mod `N_m`；伴随 `aggDegree[N_m]` 扇入计数。 |
| `bcastPayload[N_m]`、`bcastDegree[N_m]` | 每上下文 | 广播缓冲：暂存自父方向收到（或本节点为根时聚合完成）的完整结果消息，直至全部子连接确认；伴随 `bcastDegree[N_m]` 记录完成广播的子节点数。 |

缓冲回收规则。向父节点发送完成且不再引用消息后，回收 `aggPayload[k]` 与对应接收槽，并重置 `aggDegree[k]`。根节点在结果安全转入广播缓冲后释放聚合槽。全部相关子连接发送完成后回收 `bcastPayload[k]`，并重置 `bcastDegree[k]`。窗口内每条未完成消息须有独占槽，预投递数量不得超过可用接收缓冲。

### 5.3 AllReduce 原语调用过程（消息粒度）

1. 建连：组初始化时按聚合树建立真实 RC 连接（每条边一条，[4.2 节](#42-通信组初始化与销毁)）；交换机为每入端点按本跳接收窗口预投递 Recv WR；每个交换机节点维护一个长度为 `N_m` 的消息滑动窗口，表示目前能接受的消息（和报文）范围。
2. 接收：CommLib 以配对 Send-Recv 发送消息（[4.4 节](#44-协议栈与网卡行为)）。子节点方向的报文抵达后，如果在滑动窗口范围内，则由本节点 RoCE 传输层完成校验、保序、去重并回 ACK/NAK——应用层经 Recv 完成事件取得的消息保证完整且唯一；如果不在滑动窗口范围内，则丢弃报文。
3. 聚合：收到完整消息的 WC 后，对消息序号 `s` 取 `k = s mod N_m`。按入端点去重，每个端点只计一次。首个有效值初始化聚合槽，其余按算子规约。可复现规约在收齐后按固定顺序计算。
4. 上送：`aggDegree[k] == FAN-IN` 时，非根节点把结果向父节点发送，发送完成并解除引用后回收对应接收槽和聚合槽。根节点直接转第 5 步。按可用槽调整接收窗口。
5. 广播：根节点将完整结果消息写入 `bcastPayload[k]`，向每个子节点发送；中间节点自父方向收到结果消息后同样写入 `bcastPayload[k]`，向每个子节点发送，逐级下行直至主机；发送结束且收到WC消息时，清空 `bcastPayload[k]` 和 `bcastDegree[k]`。
6. 可靠性：丢包、乱序、重复全部由各跳连接独立的 RoCE 机制（GBN 或 SR 均可）处理；超时重传为保底（[9.1 节](#91-正确性)）。每步幂等性由消息唯一性（传输层去重）保证。

### 5.4 Reduce / Broadcast 原语调用过程

二者为 AllReduce 的单向简化（无双向结果分发）：

- Reduce：仅执行 [5.3 节](#53-allreduce-原语调用过程消息粒度)第 1–4 步（聚合方向），最终结果消息经接收者所在连接交付；主机 CommLib 仅执行 Send 或 Recv verbs；
- Broadcast：仅执行 [5.3 节](#53-allreduce-原语调用过程消息粒度)第 5 步（广播方向），发送者消息沿树经 `bcastPayload` 复制下行。

两原语复用与 AllReduce 相同的预配置连接与路由规则。

### 5.5 参数设置

Mode-I 逐跳流控，每条连接独立设置窗口。对有 `D−1` 个子端点的非根节点，按每个子端点一组接收缓冲、一组聚合缓冲和一组广播缓冲计，载荷空间约为 `(D+1) × N_m × M × U` 字节。按单跳 BDP 估算并忽略向上取整时约为 `(D+1) × 2BL` 字节。端侧窗口按消息数配置，还要受接收资源、可用槽数和拥塞控制约束。可复现规约按固定顺序合并完整消息。

[返回目录](#目录)

## 6 交换机连接转换模式（Mode-II）

### 6.1 概述与模块

Mode-II 面向交换机厂商提供极简设计：以“连接转换”替代完整传输终结。交换机不维护完整 RoCE 状态，仅改写并转发报文，可靠性依赖端侧主机，保证传输透明性。前提：所有网卡端点初始化为相同 PSN（[4.2 节](#42-通信组初始化与销毁)）。模块组成：`LookupTable`、`CheckDuplicate`、`AggregateData`、`RecycleBuffer`、`ReplicateData`、`TranslateHeader`、`Forward`。

单节点内部，`LookupTable` 命中后按报文类别把报文注入三条通路之一，三条通路汇入同一条模块流水线的不同位置：

#### 图 7 Mode-II 单节点模块流水线（LookupTable 按报文类别分派到三条通路）

[![第 1 册图 7 · Mode-II 报文分派](../assets/figures/inc-1-07.svg)](../assets/figures/inc-1-07.svg)

[放大查看图 7（SVG）](../assets/figures/inc-1-07.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 7 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
  modbox/.style={minimum width=4.2cm, minimum height=0.76cm},
  taglbl/.style={font=\ttfamily\footnotesize, text=textCol},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % Vertical central spine of 7 uniform-width modules
  \node[ctrlbox, modbox] (lt) at (0.0, 8.1) {LookupTable};
  \node[basebox, modbox] (cd) at (0.0, 6.1) {CheckDuplicate};
  \node[databox, modbox] (ag) at (0.0, 4.9) {AggregateData};
  \node[basebox, modbox] (rb) at (0.0, 3.7) {RecycleBuffer};
  \node[databox, modbox] (rp) at (0.0, 2.5) {ReplicateData};
  \node[ctrlbox, modbox] (th) at (0.0, 1.3) {TranslateHeader};
  \node[basebox, modbox] (fw) at (0.0, 0.1) {Forward};

  % Main downward spine arrows
  \draw[solidarr] (lt.south) -- (cd.north)
    node[pos=0.48, left=5pt, taglbl] {UP\_DATA};
  \draw[solidarr] (cd.south) -- (ag.north);
  \draw[solidarr] (ag.south) -- (rb.north);
  \draw[solidarr] (rb.south) -- (rp.north);
  \draw[solidarr] (rp.south) -- (th.north);
  \draw[solidarr] (th.south) -- (fw.north);

  % Inner right-side bypass lane: DOWN_DATA -> ReplicateData
  \draw[solidarr] (0.85, 7.72) -- (0.85, 6.72) -- (4.55, 6.72) -- (4.55, 2.5) -- (rp.east);
  \node[taglbl, below=3pt] at (3.35, 6.72) {DOWN\_DATA};

  % Outer right-side bypass lane: ACK -> TranslateHeader
  \draw[solidarr] (1.55, 7.72) -- (1.55, 7.32) -- (5.65, 7.32) -- (5.65, 1.3) -- (th.east);
  \node[taglbl, above=3pt] at (3.90, 7.32) {ACK};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 7 的等宽原图</summary>

```text
┌─────────────────────┐
│     LookupTable     │
└──────────┬───┬───┬──┘
   UP_DATA │   │   └───── ACK ─────────┐
           │   └── DOWN_DATA ────┐     │
┌──────────▼──────────┐          │     │
│   CheckDuplicate    │          │     │
└──────────┬──────────┘          │     │
           │                     │     │
┌──────────▼──────────┐          │     │
│    AggregateData    │          │     │
└──────────┬──────────┘          │     │
           │                     │     │
┌──────────▼──────────┐          │     │
│    RecycleBuffer    │          │     │
└──────────┬──────────┘          │     │
           │                     │     │
┌──────────▼──────────┐          │     │
│    ReplicateData    │◄─────────┘     │
└──────────┬──────────┘                │
           │                           │
┌──────────▼──────────┐                │
│   TranslateHeader   │◄───────────────┘
└──────────┬──────────┘
           │
┌──────────▼──────────┐
│       Forward       │
└─────────────────────┘
```

</details>

- `UP_DATA`：上行数据，经去重、聚合与缓冲回收后向父端点上送（[6.3 节](#63-allreduce-工作流程)）
- `DOWN_DATA`：下行结果，跳过聚合链路，直接复制下发至各子端点（[6.3 节](#63-allreduce-工作流程)）
- `ACK`：跳过聚合与复制，仅改写头部后原路反射回主机（[6.3 节](#63-allreduce-工作流程)）

### 6.2 状态与查询表

每通信组维护 `payload` 缓冲（MTU 数组）与 `degree` 缓冲（计数器数组），长度均为 `N`；每入端点维护报文抵达位图 `arrived[N]`。聚合槽寻址采用全局 PSN 取模，无需 SwitchML 式显式 Key 字段——regular collective 满足“元素 index ↔ PSN ↔ 内存地址”三者对齐：

```text
idx = p % N            // p 为展开后的逻辑 PSN
P   = M * W            // 每端点最大在途数据报文数
```

流分类（[3.2 节](#32-交换机查询表)结构在 Mode-II 下的取值）：分类依据 (`BTH.OpCode`, 入端口是否主端口, 当前操作上下文 Primitive&Operator)：

| BTH OpCode | is mainPort | Primitive | → 类别 |
| --- | --- | --- | --- |
| SEND w/ Imm (5) | — | — | Control |
| SEND (0/1/2/4) | true | Broadcast | Broadcast Data |
| Acknowledge (17) | false | Broadcast | Broadcast Ack |
| SEND (0/1/2/4) | false | Reduce | Reduce Data |
| Acknowledge (17) | true | Reduce | Reduce Ack |
| SEND (0/1/2/4) | false | AllReduce | AllReduce Up Data |
| SEND (0/1/2/4) | true | AllReduce | AllReduce Down Data |
| Acknowledge (17) | false | AllReduce | AllReduce Ack |

“主端口（mainPort）”：AllReduce 中为部分聚合数据出端口/全部结果入端口；Broadcast 中为广播入端口；Reduce 中为数据出端口。

以[图 2](#图-2-聚合树边端点ep1ep12与数据流向示例) 中的叶交换机 S1 为例，其查询表（AllReduce 表项）如下：

**输入匹配与分类**

| 序号 | 头部匹配字段 | 调用 | 类别 |
| --- | --- | --- | --- |
| 1 | SendWithImm | — | CTRL |
| 2 | ep1→ep2 | AllReduce,\* | `UP_DATA` |
| 3 | ep3→ep4 | AllReduce,\* | `UP_DATA` |
| 4 | ep6→ep5 | AllReduce,\* | `DOWN_DATA` |
| 5 | ep1→ep2, ACK | AllReduce,\* | ACK |
| 6 | ep3→ep4, ACK | AllReduce,\* | ACK |

**同序号的状态与转发**

| 序号 | 状态 | 扇入 | 出端点 |
| --- | --- | --- | --- |
| 1 | — | — | — |
| 2 | ctx1, ep2 | 2 | {ep5} |
| 3 | ctx1, ep4 | 2 | {ep5} |
| 4 | ctx1, ep5 | — | {ep2, ep4} |
| 5 | ctx1, ep2 | — | {ep2}（反射） |
| 6 | ctx1, ep4 | — | {ep4}（反射） |

### 6.3 AllReduce 工作流程

以一台叶交换机（子端点 ep2、ep4 接主机 ep1、ep3，父端点 ep5 接上级 ep6，即 [6.2 节](#62-状态与查询表)示例拓扑）为视角，AllReduce 分四个阶段（多节点全局视图，参照 EPIC 论文图 7；单节点内部的逐模块处理流程见[图 7](#图-7-mode-ii-单节点模块流水线lookuptable-按报文类别分派到三条通路) 与 [6.6 节](#66-算法规范性伪代码)算法）：

#### 图 8 Mode-II AllReduce 四阶段（a、b 为数据面聚合与广播，c、d 为 ACK 反射闭环）

主机 ep1、ep3 分别接交换机 ep2、ep4。(a)(b) 为数据面聚合与广播，(c)(d) 为端侧回 ACK 与首跳交换机反射闭环。

[![第 1 册图 8 · 聚合、广播与 ACK 反射](../assets/figures/inc-1-08.svg)](../assets/figures/inc-1-08.svg)

[放大查看图 8（SVG）](../assets/figures/inc-1-08.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 8 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  \tikzset{
    epnode/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, minimum width=1.15cm, minimum height=0.55cm, font=\ttfamily\footnotesize, text=textCol},
    hostnode/.style={draw=dataStroke, fill=dataFill, rounded corners=2pt, minimum width=1.65cm, minimum height=0.58cm, font=\ttfamily\footnotesize, text=dataText},
    parnode/.style={draw=ctrlStroke, fill=ctrlFill, rounded corners=2pt, minimum width=2.0cm, minimum height=0.58cm, font=\ttfamily\footnotesize, text=ctrlText},
    panel/.style={draw=grpStroke, fill=grpFill, rounded corners=4pt, line width=0.8pt}
  }

  % Panel (a) aggregate
  \draw[panel] (-0.3, 4.4) rectangle (5.7, 9.75);
  \node[anchor=west, font=\sffamily\small\bfseries, text=textCol] at (0.0, 9.4) {(a) aggregate（聚合）};
  \node[parnode] (a_par) at (2.7, 8.6) {parent.ep6};
  \node[epnode] (a_ep5) at (2.7, 7.35) {[ep5]};
  \node[epnode] (a_ep2) at (1.4, 5.95) {[ep2]};
  \node[epnode] (a_ep4) at (4.0, 5.95) {[ep4]};
  \node[hostnode] (a_h1) at (1.4, 4.8) {host.ep1};
  \node[hostnode] (a_h3) at (4.0, 4.8) {host.ep3};
  \draw[solidarr] (a_h1.north) -- (a_ep2.south) node[midway, left=2pt, font=\ttfamily\scriptsize] {data};
  \draw[solidarr] (a_h3.north) -- (a_ep4.south) node[midway, right=2pt, font=\ttfamily\scriptsize] {data};
  \draw[draw=lineCol, line width=0.95pt] (a_ep2.north) |- (2.7, 6.55);
  \draw[draw=lineCol, line width=0.95pt] (a_ep4.north) |- (2.7, 6.55);
  \draw[solidarr] (2.7, 6.55) -- (a_ep5.south);
  \node[anchor=west, font=\sffamily\scriptsize, text=ctrlText] at (3.65, 6.85) {(1) 满扇入};
  \draw[solidarr] (a_ep5.north) -- (a_par.south) node[midway, right=3pt, font=\ttfamily\scriptsize] {data};

  % Panel (b) broadcast
  \draw[panel] (7.2, 4.4) rectangle (13.4, 9.75);
  \node[anchor=west, font=\sffamily\small\bfseries, text=textCol] at (7.5, 9.4) {(b) broadcast（广播）};
  \node[parnode] (b_par) at (10.3, 8.6) {parent.ep6};
  \node[epnode] (b_ep5) at (10.3, 7.35) {[ep5]};
  \node[epnode] (b_ep2) at (9.0, 5.95) {[ep2]};
  \node[epnode] (b_ep4) at (11.6, 5.95) {[ep4]};
  \node[hostnode] (b_h1) at (9.0, 4.8) {host.ep1};
  \node[hostnode] (b_h3) at (11.6, 4.8) {host.ep3};
  \draw[solidarr] (b_par.south) -- (b_ep5.north) node[midway, right=3pt, font=\ttfamily\scriptsize] {result};
  \draw[draw=lineCol, line width=0.95pt] (b_ep5.south) -- (10.3, 6.55);
  \draw[solidarr] (10.3, 6.55) -| (b_ep2.north);
  \draw[solidarr] (10.3, 6.55) -| (b_ep4.north);
  \draw[solidarr] (b_ep2.south) -- (b_h1.north) node[midway, left=2pt, font=\ttfamily\scriptsize] {result};
  \draw[solidarr] (b_ep4.south) -- (b_h3.north) node[midway, right=2pt, font=\ttfamily\scriptsize] {result};

  % Panel (c) hosts reply ACK
  \draw[panel] (-0.3, 0.0) rectangle (5.7, 3.65);
  \node[anchor=west, font=\sffamily\small\bfseries, text=textCol] at (0.0, 3.3) {(c) hosts reply ACK（端侧回 ACK）};
  \node[epnode] (c_ep2) at (1.4, 2.2) {[ep2]};
  \node[epnode] (c_ep4) at (4.0, 2.2) {[ep4]};
  \node[hostnode] (c_h1) at (1.4, 0.7) {host.ep1};
  \node[hostnode] (c_h3) at (4.0, 0.7) {host.ep3};
  \draw[solidarr] (c_h1.north) -- (c_ep2.south) node[midway, left=2pt, font=\ttfamily\scriptsize] {ACK};
  \draw[solidarr] (c_h3.north) -- (c_ep4.south) node[midway, right=2pt, font=\ttfamily\scriptsize] {ACK};

  % Panel (d) first-hop switch reflects ACK
  \draw[panel] (7.2, 0.0) rectangle (13.4, 3.65);
  \node[anchor=west, font=\sffamily\small\bfseries, text=textCol] at (7.5, 3.3) {(d) switch reflects ACK（首跳反射）};
  \node[epnode] (d_ep2) at (9.0, 2.2) {[ep2]};
  \node[epnode] (d_ep4) at (11.6, 2.2) {[ep4]};
  \node[hostnode] (d_h1) at (9.0, 0.7) {host.ep1};
  \node[hostnode] (d_h3) at (11.6, 0.7) {host.ep3};
  \draw[solidarr, draw=ctrlStroke] (d_ep2.south) -- (d_h1.north) node[midway, right=2pt, font=\sffamily\scriptsize, text=ctrlText] {(3) 反射 ACK};
  \draw[solidarr, draw=ctrlStroke] (d_ep4.south) -- (d_h3.north);

  % Dashed reflection transition (2) from (c) to (d)
  \draw[dasharr, line width=1.1pt, draw=ctrlStroke] (c_ep4.east) -- (d_ep2.west)
    node[midway, above=3pt, fill=white, inner sep=2pt, font=\sffamily\scriptsize\bfseries, text=ctrlText] {(2) 改写头部反射};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 8 的等宽原图</summary>

```text
(a) aggregate                          (b) broadcast
       parent.ep6                             parent.ep6
           ▲                                      │
           │ data                          result │
         [ep5]                                  [ep5]
           ▲                                      │
        ┌──┴──┐ .... (1)                     ┌────┴────┐
        │     │                              ▼         ▼
     [ep2]  [ep4]                         [ep2]     [ep4]
       ▲      ▲                              │         │
  data │      │ data                         │ result  │
       │      │                              ▼         ▼
  host.ep1  host.ep3                    host.ep1  host.ep3

(c) hosts reply ACK                    (d) first-hop switch reflects ACK
     [ep2]  [ep4]  ╌╌╌╌╌╌╌╌╌ (2) ╌╌╌╌╌╌╌╌► [ep2]     [ep4]
       ▲      ▲                              │ .. (3)  │
   ACK │      │ ACK                          │         │
       │      │                              ▼         ▼
  host.ep1  host.ep3                    host.ep1  host.ep3
```

</details>

- **(a)** 聚合：上行数据随路规约后向父端点上送（图中箭头向上，朝根方向）
- **(b)** 广播：下行结果自父端点逐级复制到各主机（箭头向下，朝叶方向）
- **(c)** 端侧回 ACK：主机收到结果后回 ACK（致谢下行结果），不上送父方向
- **(d)** 首跳交换机反射 ACK：改写头部后原路折返各主机（致谢上行数据）
- **(1)** 满扇入（本例 FAN-IN=2）才向父端点上送
- **(2)** 交换机对 (c) 收到的 ACK 改写头部（反射）
- **(3)** 反射后的 ACK 回到各主机

1. CommLib 与控制信令行为同 Mode-I（[3.1](#31-报文格式)/[4.4](#44-协议栈与网卡行为) 节）；
2. 交换机按头部字段识别上行数据报文并逐模块处理：
    1. `CheckDuplicate` 识别重传：`arrived[idx]` 已置位者跳过聚合（避免重复累加）；
    2. 首传报文由 `AggregateData` 将载荷规约入 `payload[idx]`（`idx=pkt.psn%N`），并将 `degree[idx]` 加 1；
    3. 若聚合未完成（`degree[idx] < FAN-IN`），丢弃该报文（不转发）；否则将 `payload[idx]` 写回报文，形成结果报文；
    4. `ReplicateData` 按下一跳克隆报文，`TranslateHeader` 改写头部字段（源/目的 IP、目的 QP；叶交换机同时做全局 PSN ↔ 本地 PSN 的 offset 换算），`Forward` 自对应交换机端口发出；
3. 根节点将结果报文下行；各交换机识别下行报文，经 `ReplicateData`/`TranslateHeader`/`Forward` 复制转发至全部子节点；
4. 结果报文抵达 RoCE NIC 触发 ACK；该 ACK 由首跳交换机反射回 NIC（改写头部）以致谢上行数据报文。RoCE ACK 为累积确认，即使 ACK 合并亦保证正确。丢包产生的 NAK 与 ACK 同样处理：反射回发送方以触发标准 RoCE 重传。重传情形下，工作流程的每一步均幂等（重复执行不影响结果）。

`RecycleBuffer` 按连续完成进度回收。设 `q` 是从本次起点起首个尚未完成聚合的逻辑 PSN。保留最近 `P` 个连续完成结果，只有 `p < q - P` 的槽才可释放，且同时清除所有入端点的抵达记录、聚合度、载荷和槽标签。满扇入的乱序报文不能越过未完成的缺口触发回收。

空聚合：用于 Barrier（空载荷 AllReduce，`Operator=BARRIER`）与控制分组，仅更新抵达状态与聚合度、不写 `payload`；抵达满足扇入后转发。

### 6.4 Reduce / Broadcast 工作流程

1. Reduce：控制与数据报文处理同 AllReduce；接收者 RoCE NIC 回复 ACK，沿树广播至各发送者；NAK 同理；
2. Broadcast：数据从源端沿树复制。每个节点分别记录各接收分支已连续确认的最高 PSN，向源端报告这些进度的最小值。累计 ACK 丢失时，对重传引起的相同 ACK 允许重发。序列错误 NAK 请求首个缺失 PSN，只隐含确认此前报文。上送重传请求不得越过任一分支的缺口，见 [6.6 节](#66-算法规范性伪代码)。

### 6.5 组 PSN 同步

多原语支持的主要挑战是 PSN 漂移：Reduce/Broadcast 等非对称原语使各 rank 序列号漂移，破坏后续 AllReduce 的 PSN（及交换机寻址）对齐。

- work-around 方案（单原语组）：强制每组单一原语，复杂操作（如 ReduceScatter）用多个子组实现。该方案增加查询表表项：`N` 成员的组需配置 `2N+1` 个 ETH+ 组（N 个 Reduce、N 个 Broadcast、1 个 AllReduce）。考虑到单台交换机仅承载少量本地组及 `N` 的规模，表项开销可接受；交换机内存按集合通信调用时分复用。
- RoCE-Refined 方案：提供北向接口，在非对称操作后手动同步网卡上的序列号。此为最小化硬件改动，保证 Mode-II 在多样流量模式下正确。

### 6.6 算法（规范性伪代码）

以下用 Python 表示状态转移，供第 6、7 节共同使用。每个调用、方向和聚合点分别维护状态。只处理通过会话、端点、报文完整性及调用范围校验的报文。表项给出入端点集合、出端点集合和算子。返回的结果由复制、头部改写和转发模块送往各出端点。空列表表示不转发。

**序号与槽位。** 线上 PSN 为 24 位。先按连接换算偏移，再相对当前窗口的参考点展开为单调的逻辑序号 `p`。发送时按目的连接反向换算并取低 24 位。比较和取模使用展开后的序号。接收窗口和未确认序号跨度均须小于半个序号空间。恰差半圈或不能区分报文所属代际时拒绝处理。跨回绕须限制旧报文存活期或隔离连接代际，不能只靠低 24 位区分相隔一整圈的报文。

```python
def ExtendPSN(wire, ref):
    mod = 1 << 24
    d = (wire - ref) % mod
    if d == mod // 2:
        return None
    return ref + (d if d < mod // 2 else d - mod)

class Slot:
    def __init__(self):
        self.tag = None
        self.arrived = set()
        self.degree = 0
        self.payload = None
        self.parts = {}

def RecycleBuffer(pipe, begin, end):
    # 半开区间，调用方已确认所有相关端点均可释放
    assert 0 <= end - begin <= pipe.N
    for p in range(begin, end):
        i = p % pipe.N
        assert pipe.slots[i].tag == p
        pipe.slots[i] = Slot()

def AggregateData(pipe, p, ep, x):
    s = pipe.slots[p % pipe.N]
    assert ep in pipe.inputs and s.tag in (None, p)
    if ep in s.arrived:                 # 同一入端点、同一 PSN 只贡献一次
        return False
    s.tag = p
    s.arrived.add(ep)
    s.degree += 1
    if pipe.op != "BARRIER":
        if pipe.fixed:
            s.parts[ep] = x
            if s.degree == pipe.fanin:
                it = iter(pipe.inputs)
                s.payload = s.parts[next(it)]
                for e in it:
                    s.payload = pipe.combine(s.payload, s.parts[e])
        elif s.degree == 1:
            s.payload = x              # 首份有效数据初始化，不能把 0 当成 MAX/MIN 的单位元
        else:
            s.payload = pipe.combine(s.payload, x)
    return True

class Pipe:
    def __init__(self, first, end, N, inputs, op, fixed=False):
        self.inputs = tuple(inputs)
        self.fanin = len(self.inputs)
        assert 0 < self.fanin == len(set(self.inputs))
        assert 0 < N < (1 << 23) and first <= end
        self.first, self.end, self.N = first, end, N
        self.slots = [Slot() for _ in range(N)]
        self.op, self.fixed = op, fixed
        self.combine = {"SUM": lambda a, b: a + b,
                        "MAX": max, "MIN": min, "BARRIER": None}[op]
```

上例以单个数值元素表示载荷。实际规约按约定的数据类型逐元素执行。可复现规约按预定的入端点顺序归并。空聚合只计数。单入端点的复制通路直接使用原值。集合与字典表示逻辑状态，可由每入端点的位图及按需分配的缓冲实现。对同一槽的查重、更新和完成判定须原子执行，转发结果在回收前取副本。

**Mode-II 上行。** `first` 是本次首个数据 PSN，`end` 是末个数据 PSN 加一。控制分组按 [3.1 节](#31-报文格式)单独处理。`P = M × W` 为报文窗口上界。各发送方从最早未累计确认的数据到最新已发送数据的跨度不得超过 `P`。只有连续完成的前缀推进后，才能回收不再需要重传的槽。已完成槽的重复报文可重发结果，不改变规约值或回收进度。

```python
class ModeII(Pipe):
    def __init__(self, first, end, N, inputs, op, M, W, fixed=False):
        super().__init__(first, end, N, inputs, op, fixed)
        self.P = M * W
        assert M > 0 and W > 0 and N >= 2 * self.P
        self.floor = self.nextIncomplete = first

    def up(self, ep, p, x):
        if ep not in self.inputs or not self.floor <= p < min(self.end, self.floor + self.N):
            return []
        s = self.slots[p % self.N]
        fresh = AggregateData(self, p, ep, x)
        if s.degree < self.fanin:
            return []
        out = [(p, s.payload)]
        if fresh:
            while self.nextIncomplete < min(self.end, self.floor + self.N):
                q = self.nextIncomplete
                a = self.slots[q % self.N]
                if a.tag != q or a.degree != self.fanin:
                    break
                self.nextIncomplete += 1
            low = max(self.first, self.nextIncomplete - self.P)
            RecycleBuffer(self, self.floor, low)
            self.floor = low
        return out
```

下行结果按出端点集合复制，不重复规约。AllReduce 的确认沿原连接反射，Reduce 的确认沿树分发。Broadcast 的数据只复制，确认按 [6.4 节](#64-reduce--broadcast-工作流程)汇总。以下 `acked` 初值为各子端点的 `first - 1`，`sent` 为各子端点已连续发送的最高 PSN。序列错误 NAK 中的 `p` 指首个期望报文，只隐含确认到 `p - 1`。

```python
def BroadcastFeedback(acked, sent, ep, kind, p):
    if ep not in acked or kind not in ("ACK", "SEQ_NAK"):
        return []
    if p > sent[ep]:
        return []
    if kind == "SEQ_NAK":
        if p <= acked[ep]:
            return []
        acked[ep] = p - 1
        return [("SEQ_NAK", min(acked.values()) + 1)]
    if p < acked[ep]:
        return []
    acked[ep] = p
    return [("ACK", min(acked.values()))]
```

确认反馈只对有已发送数据的当前调用生效。允许重发相同的累计 ACK，以便上次 ACK 丢失时恢复。其他 NAK 类型按传输层错误类别处理，不进入序列错误分支。

### 6.7 可靠机制兼容性

**Mode-II 的重传处理**

1. Go-Back-N（GBN）：超时与 NAK 触发发送方自首个缺失 PSN 起重传；ETH+ 处理重传保持幂等。可选优化：交换机端点状态维护 `epsn`（预期 PSN），立即丢弃乱序报文——与接收方逻辑一致（接收方本会对乱序报文回 NAK），并减少交换机缓冲访问开销；
2. 选择性重传（SR）：若端点和交换机均支持选择确认，Broadcast 只能报告全部接收分支均已确认的区间。不能合并区间时，仅在双方支持回退到累积确认的条件下省略选择确认信息。

### 6.8 参数设置

设 `B` 以字节/秒计，`L` 以秒计。全组按相同的消息切分上界 `M` 和有效载荷长度 `U` 计算。消息窗口为 `W`，报文窗口为 `P`，数组长度为 `N`。令 `T_ack` 为发送到收到允许窗口前移的反馈所需的时间。以两叶间最长 2(H−1) 跳、反馈原路返回且忽略处理和排队时延为例，T_ack 约为 4(H−1)L。若返回的规约结果直接构成确认，按实际闭环时延计算，不再重复计入回程。满速目标为

```math
\begin{aligned}
W_{\rm target} &= \left\lceil \frac{B T_{\rm ack}}{MU} \right\rceil \\
P &= MW, \qquad N \geq 2P
\end{aligned}
```

`W_target` 是满速估算值。实际 `W` 取正整数，并服从缓冲与拥塞约束。无论是否达到目标速率，每个窗口均须满足 `N ≥ 2MW`。分组数不足 `M` 的短消息仍按上界预留。控制报文另行计数，不占用数据槽。

[9.4 节](#94-空间开销)按各段带宽时延积比较载荷量级。实际单个聚合数组至少按 `N × U` 字节分配，每端点位图、计数、槽标签和可复现规约所需的独立输入缓冲另计。

[返回目录](#目录)

## 7 交换机连接增强模式（Mode-III）

### 7.1 概述

Mode-III 介于 Mode-I 的全栈复杂性与 Mode-II 的极简性之间：提供逐跳重传（每个交换机跳独立确认与重传），但无需完整的消息分组/重组开销。处理粒度为包（MTU）。与 Mode-II 相同，要求全组端点初始化为相同 PSN（[4.2 节](#42-通信组初始化与销毁)）。

相对 Mode-II（[图 7](#图-7-mode-ii-单节点模块流水线lookuptable-按报文类别分派到三条通路)），单节点模块流水线新增 `ReceiveAck`、`SendAck`、`Retransmission` 三个模块以支撑逐跳可靠性；数据不分上下行统一为 `DATA` 类（方向由管道表达），`ACK` 由本节点消费而不再反射（[7.3 节](#73-状态与查询表)）：

#### 图 9 Mode-III 单节点模块流水线（新增 ACK 收发与逐跳重传，虚线为触发关系）

[![第 1 册图 9 · Mode-III 触发与重传](../assets/figures/inc-1-09.svg)](../assets/figures/inc-1-09.svg)

[放大查看图 9（SVG）](../assets/figures/inc-1-09.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 9 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
  leftmod/.style={minimum width=3.8cm, minimum height=0.76cm},
  rightmod/.style={minimum width=3.8cm, minimum height=0.76cm},
  taglbl/.style={font=\ttfamily\footnotesize, text=textCol},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % Wide top LookupTable spanning both columns (-1.9 to +7.5 -> width 9.4cm, center 2.8)
  \node[ctrlbox, minimum width=9.4cm, minimum height=0.80cm] (lt) at (2.8, 7.4) {LookupTable};

  % Left vertical spine (x = 0.0)
  \node[basebox, leftmod] (cd) at (0.0, 5.6) {CheckDuplicate};
  \node[databox, leftmod] (ag) at (0.0, 4.3) {AggregateData};
  \node[databox, leftmod] (rp) at (0.0, 3.0) {ReplicateData};
  \node[ctrlbox, leftmod] (th) at (0.0, 1.7) {TranslateHeader};
  \node[basebox, leftmod] (fw) at (0.0, 0.2) {Forward};

  % Right column (x = 5.6)
  \node[ctrlbox, rightmod] (ra) at (5.6, 5.6) {(1) ReceiveAck};
  \node[ctrlbox, rightmod] (rb) at (5.6, 4.3) {RecycleBuffer};
  \node[ctrlbox, rightmod] (sa) at (5.6, 3.0) {(2) SendAck};
  \node[ctrlbox, rightmod] (rt) at (5.6, 1.7) {(3) Retransmission};

  % Solid DATA and ACK arrows from LookupTable
  \draw[solidarr] (0.0, 7.0) -- (cd.north)
    node[pos=0.35, left=5pt, taglbl] {DATA};
  \draw[solidarr] (5.6, 7.0) -- (ra.north)
    node[pos=0.45, right=5pt, taglbl] {ACK};

  % Left spine solid arrows
  \draw[solidarr] (cd.south) -- (ag.north);
  \draw[solidarr] (ag.south) -- (rp.north);
  \draw[solidarr] (rp.south) -- (th.north);
  \draw[solidarr] (th.south) -- (fw.north);

  % ReceiveAck -> RecycleBuffer (dashed trigger)
  \draw[dasharr] (ra.south) -- (rb.north);

  % Dashed trigger from DATA wire -> (2) SendAck via middle channel (x = 2.8)
  \fill[lineCol] (0.0, 6.32) circle (1.6pt);
  \draw[dasharr] (0.0, 6.32) -- (2.8, 6.32) -- (2.8, 3.0) -- (sa.west);

  % Dashed trigger from TranslateHeader->Forward wire -> (3) Retransmission
  \fill[lineCol] (0.0, 0.95) circle (1.6pt);
  \draw[dasharr] (0.0, 0.95) -- (2.8, 0.95) -- (2.8, 1.7) -- (rt.west);

  % Solid timer arrow from (3) Retransmission -> Forward
  \draw[solidarr] (rt.south) |- (fw.east);
  \node[taglbl, right=5pt] at (5.6, 0.78) {timer};

  % Bottom subtle legend
  \node[font=\sffamily\footnotesize, text=mutedCol, align=center] at (2.8, -0.78)
    {实线 = 报文流经通路\qquad 虚线 = 触发关系\qquad (1)(2)(3) 为 Mode-III 新增模块};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 9 的等宽原图</summary>

```text
┌───────────────────────────────────────────────────┐
│                    LookupTable                    │
└──────────┬──────────────────────────────┬─────────┘
      DATA │                              │ ACK
           ├╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌┐              │
┌──────────▼──────────┐    ╎     ┌────────▼─────────┐
│   CheckDuplicate    │    ╎     │    ReceiveAck    │ ......... (1)
└──────────┬──────────┘    ╎     └────────┬─────────┘
           │               ╎              ╎
┌──────────▼──────────┐    ╎     ┌────────▼─────────┐
│    AggregateData    │    ╎     │   RecycleBuffer  │
└──────────┬──────────┘    ╎     └──────────────────┘
           │               ╎
┌──────────▼──────────┐    ╎     ┌──────────────────┐
│    ReplicateData    │    └╌╌╌╌►│     SendAck      │ ......... (2)
└──────────┬──────────┘          └──────────────────┘
           │
┌──────────▼──────────┐          ┌──────────────────┐
│   TranslateHeader   │    ┌╌╌╌╌►│  Retransmission  │ ......... (3)
└──────────┬──────────┘    ╎     └────────┬─────────┘
           ├╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌┘              │ timer
┌──────────▼──────────┐                   │
│       Forward       │◄──────────────────┘
└─────────────────────┘
```

</details>

- **(1)** ReceiveAck：出端点收到 ACK，更新 lastAcked，进而触发 RecycleBuffer 推进 psnStart（[7.2 节](#72-管道pipe抽象)）
- **(2)** SendAck：接收端点逐跳确认连续收到的前缀，检测到缺口时可请求从期望 PSN 重传，见 [7.8 节](#78-算法规范性伪代码)。
- **(3)** Retransmission：resend 计时器超时后自 lastAcked+1 起重发（[7.4 节](#74-allreduce-工作流程)第 5 条）

实线为报文实际流经的通路，虚线为触发关系；(1)(2)(3) 为 Mode-III 相对 Mode-II 新增的模块

### 7.2 管道（Pipe）抽象

Mode-III 引入管道抽象来描述上下文和端点状态，在每个交换机跳管理缓冲就绪与传输可靠性。每条管道包含 `payload` 缓冲与 `degree` 缓冲（长度均为 `N`），并维护 `psnStart` 表示合法 PSN 区间 `[psnStart, psnStart+N)`。管道关联一个或多个入端点（其数量即 `FAN-IN`）与一个或多个出端点。

#### 图 10 管道抽象（Pipe）

图中以一个入端点和一个出端点为例。管道内的数组由关联端点共享。

[![第 1 册图 10 · 管道与收发状态](../assets/figures/inc-1-10.svg)](../assets/figures/inc-1-10.svg)

[放大查看图 10（SVG）](../assets/figures/inc-1-10.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 10 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
  colhdr/.style={font=\sffamily\footnotesize\bfseries, text=mutedCol},
  fldtxt/.style={font=\ttfamily\footnotesize, text=ctrlText, anchor=west},
  ioarr/.style={draw=lineCol, line width=1.0pt, ->},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % ==================== Column 1: incoming endpoints ====================
  \node[colhdr] at (0.0, 2.02) {incoming endpoints};
  \node[ctrlbox, minimum width=3.8cm, minimum height=3.1cm] (ep1) at (0.0, 0.0) {};
  \node[font=\sffamily\small\bfseries, text=ctrlText] at (0.0, 1.08) {Endpoint 1};
  \node[font=\sffamily\footnotesize, text=mutedCol] at (0.0, 0.66) {(Recv States)};
  \draw[draw=ctrlStroke!45, line width=0.6pt] (-1.62, 0.36) -- (1.62, 0.36);
  \node[fldtxt] at (-1.52, -0.18) {arrived[N]};
  \node[fldtxt] at (-1.52, -0.78) {epsn};
  \draw[dotline] (-0.52, -0.78) -- (0.98, -0.78);
  \node[font=\sffamily\footnotesize, text=mutedCol, anchor=east] at (1.56, -0.78) {(1)};

  % External arrows on left of Endpoint 1
  \draw[ioarr] (-3.65, 0.65) -- (-1.90, 0.65)
    node[midway, above=2pt, font=\ttfamily\footnotesize, text=textCol] {data pkt};
  \draw[ioarr] (-1.90, -0.65) -- (-3.65, -0.65)
    node[midway, below=2pt, font=\ttfamily\footnotesize, text=textCol] {ACK};

  % ==================== Column 2: Pipe ====================
  \node[colhdr, text=dataText] at (4.9, 2.02) {Pipe};
  \node[databox, minimum width=3.2cm, minimum height=3.1cm] (pipe) at (4.9, 0.0) {};
  \node[font=\ttfamily\small, text=dataText] at (4.9, 0.66) {payload[N]};
  \node[font=\ttfamily\small, text=dataText] at (4.9, 0.00) {degree[N]};
  \node[font=\ttfamily\small, text=dataText] at (4.9, -0.66) {psnStart};

  % Callout (2) below Pipe
  \draw[dotline] (pipe.south) -- (4.9, -2.05) -- (5.55, -2.05);
  \node[font=\sffamily\footnotesize, text=mutedCol, anchor=west] at (5.62, -2.05) {(2)};

  % ==================== Column 3: outgoing endpoints ====================
  \node[colhdr] at (9.8, 2.02) {outgoing endpoints};
  \node[ctrlbox, minimum width=3.8cm, minimum height=3.1cm] (epA) at (9.8, 0.0) {};
  \node[font=\sffamily\small\bfseries, text=ctrlText] at (9.8, 1.08) {Endpoint A};
  \node[font=\sffamily\footnotesize, text=mutedCol] at (9.8, 0.66) {(Send States)};
  \draw[draw=ctrlStroke!45, line width=0.6pt] (8.18, 0.36) -- (11.42, 0.36);
  \node[fldtxt] at (8.28, -0.04) {lastAcked};
  \node[fldtxt] at (8.28, -0.58) {maxPsnSent};
  \node[fldtxt] at (8.28, -1.12) {resend timer};

  % External arrows on right of Endpoint A
  \draw[ioarr] (11.70, 0.65) -- (13.45, 0.65)
    node[midway, above=2pt, font=\ttfamily\footnotesize, text=textCol] {data};
  \draw[ioarr] (13.45, -0.65) -- (11.70, -0.65)
    node[midway, below=2pt, font=\ttfamily\footnotesize, text=textCol] {ACK};

  % ==================== Internal connecting arrows ====================
  \draw[solidarr, line width=1.1pt] (ep1.east) -- (pipe.west);
  \draw[solidarr, line width=1.1pt] (pipe.east) -- (epA.west);
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 10 的等宽原图</summary>

```text
      incoming endpoints        Pipe         outgoing endpoints
     ┌──────────────────┐  ┌────────────┐  ┌──────────────────┐
data │ Endpoint 1       │  │            │  │ Endpoint A       │
────►│ (Recv States)    │  │ payload[N] │  │ (Send States)    │────► data
pkt  │                  │─►│ degree[N]  │─►│                  │
◄────│  arrived[N]      │  │ psnStart   │  │  lastAcked       │◄──── ACK
ACK  │  epsn ...... (1) │  │            │  │  maxPsnSent      │
     │                  │  │            │  │  resend timer    │
     └──────────────────┘  └─────┬──────┘  └──────────────────┘
                                 └--- (2)
```

</details>

- **(1)** 就绪检查（接收判定）：`pkt.psn` ∈ \[psnStart, psnStart+N) 时才接收
- **(2)** 滑动回收（窗口推进）：psnStart = min{ `o.lastAcked` | o ∈ outgoing } + 1

- 入端点接收合法区间内的数据，在本跳保存成功后只确认连续前缀。有缺口时可发送序列错误 NAK。已收到的重传报文不得再次规约，已回收的旧副本可重发累计 ACK。超过窗口上界的报文不写入缓冲。结果满扇入后按出端点集合发送。
- 出端点只接受与当前连接和调用匹配、且不超过本端连续发送上界的反馈。管道按全部出端点的最小累计确认号滑动。收到序列错误 NAK 时不得把所请求的 PSN 当作已确认报文。

### 7.3 状态与查询表

每端点状态：配置 `(remote, ip, qp, port)`——其中 `remote` 为对端端点引用，即同一条边另一端端点的连接信息（对端 IP、对端 QP），与本端 `port`（送达对端的交换机出端口）共同用于构造发往对端的报文头部（数据、ACK/NAK 与重传报文均经此寻址）；接收状态 `arrived[N]`、`epsn`、数据进入的 `toPipe`；发送状态 `resend` 计时器、`lastAcked`、`maxPsnSent`、本端发送数据所来自的 `fromPipe`。

以[图 2](#图-2-聚合树边端点ep1ep12与数据流向示例) 之交换机 S1 为例，Mode-III 查询表（与 Mode-II 的差异为：数据不分上下行统一为 DATA 类，由管道方向表达；ACK 不再反射而由本节点消费）：

**输入匹配与分类**

| 序号 | 头部匹配字段 | 调用 | 类别 |
| --- | --- | --- | --- |
| 1 | SendWithImm | — | CTRL |
| 2 | ep1→ep2 | AllReduce,\* | DATA |
| 3 | ep3→ep4 | AllReduce,\* | DATA |
| 4 | ep6→ep5 | AllReduce,\* | DATA |
| 5 | ep1→ep2, ACK | AllReduce,\* | ACK |
| 6 | ep3→ep4, ACK | AllReduce,\* | ACK |
| 7 | ep6→ep5, ACK | AllReduce,\* | ACK |

**同序号的状态与转发**

| 序号 | 状态 | 扇入 | 出端点 |
| --- | --- | --- | --- |
| 1 | — | — | — |
| 2 | ctx1, ep2 | 2 | {ep5} |
| 3 | ctx1, ep4 | 2 | {ep5} |
| 4 | ctx1, ep5 | 1 | {ep2, ep4} |
| 5 | ctx1, ep2 | — | — |
| 6 | ctx1, ep4 | — | — |
| 7 | ctx1, ep5 | — | — |

### 7.4 AllReduce 工作流程

1. CommLib 与 RoCE NIC 行为与 Mode-I/II 一致；
2. 上行数据报文由聚合管道处理：多个入端点、一个出端点；
3. 下行报文由广播管道对称处理：一个入端点、多个出端点；
4. 根节点只有一个管道，连接上行数据报文和下行结果报文：多个入端点、多个出端点——聚合满扇入后直接转为向全部出端点（子方向）广播，无单独的上/下行管道切换；
5. 出端点收到有效序列错误 NAK 时，从请求的 PSN 开始重传。交换机收到乱序报文时 **SHOULD** 主动请求缺失报文。未启用主动 NAK 时仍须通过超时恢复。

### 7.5 Reduce / Broadcast 工作流程

每台交换机各使用一条管道，实现单向数据流（Reduce 用聚合管道，Broadcast 用广播管道）。

### 7.6 组 PSN 同步

聚合树的边允许双向传输。对于 Reduce / Broadcast 等单向操作，只有在有效确认推进后，才将该操作未使用的反向流的逻辑序号进度同步到已确认的组进度。系统 **MUST NOT** 因重复 ACK、NAK 所请求的报文或另一方向的进度跳过尚未接收的有效数据。组内序号与网卡本地 PSN 的换算见 [3.1 节](#31-报文格式)。

### 7.7 拥塞控制的速率同步

Mode-III 中各 rank 窗口独立推进。若各 rank 经历不同拥塞状况，受拥塞者慢、未受拥塞者快；更优选择是由交换机减速较快的 rank，避免过量发送与丢弃（超出管道 PSN 区间）。在首跳交换机上，若报文因超出 PSN 区间被丢弃，交换机 **SHOULD** 向发送方回复拥塞信号（如 DCQCN 的 CNP）以减速该 rank。

### 7.8 算法（规范性伪代码）

沿用 [6.6 节](#66-算法规范性伪代码)的 `Pipe`、序号展开、查重、聚合和回收操作。下面给出一条管道采用累积确认和回退重传时的状态转移。每个入端点的 `epsn` 指向第一个未连续收到的报文。每个出端点的 `lastAcked` 只记录已确认的连续前缀。变量 `nextSend` 指向尚未首次发送的最小序号。例中只有连续就绪的结果才按序发出，`send` 事件表示已交付对应出端点的发送队列。

```python
class ModeIII(Pipe):
    def __init__(self, first, end, N, inputs, outputs, op, fixed=False):
        super().__init__(first, end, N, inputs, op, fixed)
        self.outputs = tuple(outputs)
        assert self.outputs and len(self.outputs) == len(set(self.outputs))
        self.psnStart = self.nextSend = first
        self.epsn = dict.fromkeys(self.inputs, first)
        self.lastAcked = dict.fromkeys(self.outputs, first - 1)
        self.maxPsnSent = dict.fromkeys(self.outputs, first - 1)
        self.timer = dict.fromkeys(self.outputs, False)

    def data(self, ep, p, x):
        if ep not in self.epsn or not self.first <= p < self.end:
            return []
        limit = min(self.end, self.psnStart + self.N)
        if p < self.epsn[ep]:                  # 包括已回收的重复报文
            return [("ACK", ep, self.epsn[ep] - 1)]
        if p >= limit:
            return [("SEQ_NAK", ep, self.epsn[ep])]
        AggregateData(self, p, ep, x)
        while self.epsn[ep] < limit:
            q = self.epsn[ep]
            s = self.slots[q % self.N]
            if s.tag != q or ep not in s.arrived:
                break
            self.epsn[ep] += 1
        k = self.epsn[ep]
        events = [("ACK", ep, k - 1) if p < k else ("SEQ_NAK", ep, k)]
        while self.nextSend < limit:
            q = self.nextSend
            s = self.slots[q % self.N]
            if s.tag != q or s.degree != self.fanin:
                break
            for out in self.outputs:
                events.append(("send", out, q, s.payload))
                self.maxPsnSent[out] = q
                if not self.timer[out]:
                    self.timer[out] = True
            self.nextSend += 1
        return events

    def feedback(self, out, kind, p):
        if out not in self.lastAcked or kind not in ("ACK", "SEQ_NAK"):
            return []
        if not self.lastAcked[out] < p <= self.maxPsnSent[out]:
            return []                          # 已确认、陈旧或尚未发送
        ack = p if kind == "ACK" else p - 1
        if ack > self.lastAcked[out]:
            self.lastAcked[out] = ack
            start = min(self.lastAcked.values()) + 1
            RecycleBuffer(self, self.psnStart, start)
            self.psnStart = start
            self.timer[out] = ack < self.maxPsnSent[out]
        if kind == "SEQ_NAK":
            return self.Retransmission(out)
        return []

    def Retransmission(self, out):
        if not self.timer.get(out, False):
            return []
        events = []
        for p in range(self.lastAcked[out] + 1, self.maxPsnSent[out] + 1):
            s = self.slots[p % self.N]
            assert s.tag == p and s.degree == self.fanin
            events.append(("send", out, p, s.payload))
        return events
```

1. `DATA` 进入入端点的 `toPipe`，反馈进入相应出端点的 `fromPipe`。先检查连接、调用和反馈类型。对序列错误 NAK，重传从所请求的 PSN 开始，不能把该 PSN 记为已确认。其他综合征交由相应的传输层状态机处理。
2. 收到的载荷已可靠保存在本跳后才可确认。乱序报文可暂存，但不得跨越缺口累计确认。已回收报文的重复副本只触发重发累计 ACK。调用结束时须保留足够的确认状态，直至对端不再依赖该确认或由安全的调用切换替代。
3. `timer` 表示是否存在未确认报文。首次出现未确认报文时启动计时。新报文和重复 ACK 不得推迟最早未确认报文的超时。确认前移后若仍有在途报文则重置计时，否则停止。超时或有效序列错误 NAK 触发重传后，为仍未确认的报文重新计时。重传使用原 PSN、原操作码、载荷和连接上下文重建报文，不能再次规约。
4. 各出端点独立确认，仅当所有出端点都已确认时才回收相应槽。按管道串行化状态更新或提供等效的原子性。示例采用 GBN。使用 SR 时须维护选择确认状态，保持连续前缀及回收条件不变。

### 7.9 参数设置

逐跳重传按单跳往返带宽时延积估算。沿用 [6.8 节](#68-参数设置)的单位。以消息为单位的满速窗口估算值和报文槽下界分别为

```math
\begin{aligned}
W_{\rm target} &= \left\lceil \frac{2BL}{MU}\right\rceil \\
P &= MW, \qquad N \geq 2P
\end{aligned}
```

每条管道独立计算可用槽数，实际 `W` 受接收资源与拥塞控制约束。单个管道的载荷数组按 `N × U` 字节配置，单独分配的其他管道、输入副本与元数据另计。根节点仅计一条合并管道。

[返回目录](#目录)

## 8 派生原语

- Barrier = 空载荷（`Operator=BARRIER`）AllReduce，利用规约树的同步性质；
- ReduceScatter = 多个 Reduce 顺序执行（每段不同 root）；
- AllGather = 多个 Broadcast 顺序执行。

派生原语由控制平面在组初始化时映射为对应基础原语的流量模式（[4.2 节](#42-通信组初始化与销毁)的 `2N+1` 规则预配置）。

[返回目录](#目录)

## 9 正确性与模式分析

三种模式在正确性、传输效率、逻辑简单性、空间简单性、丢包容忍五个维度各有优势；实现方可按硬件能力与场景取舍。

五个维度的总体对比见下表（★ 越多越好；逐项论证见 [9.1](#91-正确性)–[9.5](#95-丢包容忍) 节）：

| 属性 | Mode-I | Mode-II | Mode-III |
| --- | --- | --- | --- |
| 正确性（Correctness） | ★★★ | ★★★ | ★★★ |
| 传输效率（Transmission Efficiency） | ★★½ | ★★★ | ★★★ |
| 逻辑简单性（Logic Simplicity） | ★☆☆ | ★★★ | ★★☆ |
| 空间简单性（Space Simplicity） | ★★½ | ★☆☆ | ★★★ |
| 丢包容忍（Loss Tolerance） | ★★★ | ★☆☆ | ★★★ |

9.3“逻辑复杂度”与 9.4“空间开销”为逆向表述——复杂度/开销越低，本表★越多。

### 9.1 正确性

协议正确性立足两大支柱：与单节点计算的等价性（每个结果依赖的数据元素不缺失、不重复、不错对象）与协议终止性。

- Mode-I：正确性继承自底层 RoCE 传输层——IncEngine 只处理有序、唯一、有效的报文，按 PSN 顺序索引数据元素即可保证聚合准确。
- Mode-II：每个发送方未累计确认的区间至多覆盖 `P = M × W` 个数据报文。若首个未完成聚合的序号为 `q`，则未贡献该序号的慢端尚未完成本轮，快端也不能越过 `q + P − 1`。所有参与方已发送至 `q−1`，故可释放 `q−P` 以前的结果。保留区间 `[q−P, q+P)` 至多占 `2P` 个槽。该推理要求发端按累计进度限制跨度、各端点的序号及分片对齐，并排除跨代旧报文。
- Mode-III：同样依靠逐跳重传与冗余检测；每个计算缓冲维护恰与其容量（`N`）相同的合法 PSN 区间，防止 PSN 差大于或等于 `N` 的报文别名到同一内存位置。

终止性以成员持续运行、重传得到调度、数据和确认在重试预算内最终可达为前提。超时提供恢复机会，不能保证永久断链或无限丢包时成功。超出重试预算或发生不可恢复故障时，按[第 10 节](#10-回退与系统容错)处理。

### 9.2 传输效率

交换机均为存储转发模型，但粒度不同：Mode-I 为消息粒度（`M` 个 MTU，须收齐整条消息才处理），Mode-II/III 为包（MTU）粒度流水线。

#### 图 11 传输效率对比（存储转发粒度）

左右对比报文粒度流水线（Mode-II/III）与消息粒度存储转发（Mode-I）的传输时间开销。

| 转发单位 | 图中时延表达式 |
| --- | --- |
| 报文 | `(2H−2)L + (2H−3)U/B + S/B` |
| 消息 | `(2H−2)L + (2H−3)MU/B + S/B` |

[![第 1 册图 11 · 包交换与消息交换](../assets/figures/inc-1-11.svg)](../assets/figures/inc-1-11.svg)

[放大查看图 11（SVG）](../assets/figures/inc-1-11.svg) · [插图索引](#插图索引)

<details>
<summary>展开图 11 的 LaTeX TikZ 源码</summary>

```latex
\documentclass[tikz,border=10pt]{standalone}
\usepackage{xeCJK}
\usepackage{amsmath}
\usetikzlibrary{arrows.meta,positioning,fit,calc,backgrounds,decorations.pathreplacing,shapes.geometric}
\setmainfont{Microsoft YaHei}
\setsansfont{Microsoft YaHei}
\setmonofont{Consolas}
\setCJKmainfont{Microsoft YaHei}
\setCJKsansfont{Microsoft YaHei}
\setCJKmonofont{Microsoft YaHei}

\definecolor{boxFill}{HTML}{EAF6FF}
\definecolor{boxStroke}{HTML}{2873AA}
\definecolor{ctrlFill}{HTML}{E4F1FF}
\definecolor{ctrlStroke}{HTML}{2373AE}
\definecolor{ctrlText}{HTML}{103C63}
\definecolor{dataFill}{HTML}{D9F7F2}
\definecolor{dataStroke}{HTML}{138579}
\definecolor{dataText}{HTML}{075448}
\definecolor{grpFill}{HTML}{F7FAFC}
\definecolor{grpStroke}{HTML}{7FA4C0}
\definecolor{lineCol}{HTML}{305A77}
\definecolor{textCol}{HTML}{103555}
\definecolor{mutedCol}{HTML}{4A6B82}
\definecolor{bandFill}{HTML}{F2F7FB}

\tikzset{
  >=Stealth,
  every node/.style={font=\sffamily\small, text=textCol},
  basebox/.style={draw=boxStroke, fill=boxFill, rounded corners=2pt, line width=0.9pt, align=center, minimum height=7.5mm},
  ctrlbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  databox/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=1pt, align=center, minimum height=7.5mm},
  grpbox/.style={draw=grpStroke, fill=grpFill, rounded corners=3pt, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.95pt, ->},
  solidbi/.style={draw=lineCol, line width=0.95pt, <->},
  dasharr/.style={draw=lineCol, line width=0.9pt, dashed, ->},
  dashbi/.style={draw=lineCol, line width=0.9pt, dashed, <->},
  dotline/.style={draw=grpStroke, line width=0.8pt, densely dotted},
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % Left panel: (a) packet switching (Mode-II/III)
  \node[anchor=west, font=\sffamily\small\bfseries, text=dataText, align=left] at (0.0, 4.55)
    {(a) packet switching (Mode-II/III)\\{\footnotesize 存储转发粒度 = 报文 $U$}};
  \node[anchor=east, font=\ttfamily\footnotesize] at (0.85, 3.45) {hop1};
  \node[anchor=east, font=\ttfamily\footnotesize] at (0.85, 2.75) {hop2};
  \node[anchor=east, font=\ttfamily\footnotesize] at (0.85, 2.05) {hop3};
  \node[anchor=east, font=\ttfamily\footnotesize] at (0.85, 1.4) {...};

  \foreach \k in {0,1,2,3} {
    \fill[dataStroke!85] (1.0+\k*0.44, 3.25) rectangle ++(0.40, 0.4);
    \fill[dataStroke!70] (1.44+\k*0.44, 2.55) rectangle ++(0.40, 0.4);
    \fill[dataStroke!55] (1.88+\k*0.44, 1.85) rectangle ++(0.40, 0.4);
  }
  \node[font=\ttfamily\footnotesize, text=mutedCol] at (2.1, 1.4) {...};
  \draw[solidbi, draw=dataStroke] (2.6, 1.4) -- (4.3, 1.4) node[midway, above=1pt, font=\ttfamily\scriptsize, text=dataText] {$S/B$};
  \node[anchor=west, font=\sffamily\footnotesize, text=dataText] at (0.35, 0.65) {$(2H-2)L + (2H-3)U/B + S/B$};

  % Vertical separator
  \draw[dotline] (6.15, 0.35) -- (6.15, 5.0);

  % Right panel: (b) message switching (Mode-I)
  \node[anchor=west, font=\sffamily\small\bfseries, text=ctrlText, align=left] at (6.65, 4.55)
    {(b) message switching (Mode-I)\\{\footnotesize 存储转发粒度 = 消息 $M \times U$}};
  \node[anchor=east, font=\ttfamily\footnotesize] at (7.5, 3.45) {hop1};
  \node[anchor=east, font=\ttfamily\footnotesize] at (7.5, 2.75) {hop2};
  \node[anchor=east, font=\ttfamily\footnotesize] at (7.5, 2.05) {hop3};
  \node[anchor=east, font=\ttfamily\footnotesize] at (7.5, 1.4) {...};

  \fill[ctrlStroke!85] (7.65, 3.25) rectangle ++(1.9, 0.4);
  \fill[ctrlStroke!70] (9.65, 2.55) rectangle ++(1.9, 0.4);
  \fill[ctrlStroke!55] (11.65, 1.85) rectangle ++(1.9, 0.4);
  \node[font=\ttfamily\footnotesize, text=mutedCol] at (13.1, 1.4) {...};
  \node[anchor=west, font=\sffamily\footnotesize, text=ctrlText] at (7.2, 0.65) {$(2H-2)L + (2H-3)MU/B + S/B$};

  % Common time axis
  \draw[solidarr, line width=1.1pt] (0.35, -0.05) -- (13.6, -0.05) node[midway, fill=white, inner sep=4pt, font=\ttfamily\small] {time};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 11 的等宽原图</summary>

```text
(a) packet switching (Mode-II/III)     (b) message switching (Mode-I)

hop1 │██│                              hop1 │████████│
hop2    │██│                           hop2          │████████│
hop3       │██│                        hop3                   │████████│
 ...          ...  │◄── S/B ──►│        ...                        ...
     (2H-2)L + (2H-3)U/B + S/B              (2H-2)L + (2H-3)MU/B + S/B
     ───────────────────────── time ────────────────────────►
```

</details>

- **(a)** 包交换（Mode-II/III）：存储转发粒度 = 一个报文（U 字节）
- **(b)** 消息交换（Mode-I）：存储转发粒度 = 一条消息（M×U 字节）

设 AllReduce 在深度 `H` 的聚合树上执行，两叶节点间路径含 `2H-2` 条边、途经 `2H-3` 台中间交换机，应用数据总量 `S` 字节。总时间由传播时延与传输时延组成：

```math
\begin{aligned} T_{\mathrm{Mode\text{-}I}} &= (2H-2)L + (2H-3)\frac{MU}{B}+\frac{S}{B} \\
T_{\mathrm{Mode\text{-}II/III}} &= (2H-2)L + (2H-3)\frac{U}{B}+\frac{S}{B} \end{aligned}
```

Mode-II/III 相对 Mode-I 减少传输时间 `(2H-3)(M-1)·U/B`。实践中若 `S ≫ M·U`（超大消息）或 `L ≫ S/B`（极小消息），此优势不显著。

### 9.3 逻辑复杂度

按实现模块数与代码行数比较，从简单到复杂依次为：Mode-II &lt; Mode-III &lt; Mode-I。

### 9.4 空间开销
下表列出理想带宽时延积下的载荷量级，用于模式比较。实际分配还取决于消息取整、窗口倍数、管道数量和实现开销，须按各模式的槽数逐项计算。

| 模式 | 流控范围 | 基本开销 | 可复现规约开销 |
| --- | --- | --- | --- |
| Mode-I | 逐跳 | `≈(D+1)×2BL` | （天然可复现） |
| Mode-II | 端到端 | `4(H-1)BL` | `4(H-1)(D+1)BL` |
| Mode-III | 逐跳 | `4BL` | `(D+1)×2BL` |

不同模式的开销随树高、扇入度和可复现要求变化，不能对所有拓扑给出固定排序。Mode-I 按固定顺序规约。Mode-III 采用非可复现规约时可共享聚合缓冲。

### 9.5 丢包容忍

设 `r` 为报文传输成功率（`1-r` 为丢包率），`F(r)` 为吞吐衰减因子；深度 `H` 的聚合树上 AllReduce 数据报文途经 `2H-2` 跳（第 `i` 跳向第 `i+1` 跳：`1≤i≤H-1` 为上行，`H≤i≤2H-2` 为下行）。

- Mode-I/III（逐跳独立重传）：兄弟节点间传输相互独立，父节点吞吐由最慢子节点同步——逐跳按 `min` 衰减：

```math
\begin{aligned} T_i &= B && (i=1) \\
T_i &= T_{i-1}\cdot\min_{j\in\mathrm{children}(i)} F(r_j) && \text{上行段} \\
T_i &= T_{i-1}\cdot\min_{j\in\mathrm{siblings}(i)} F(r_j) && \text{下行段} \end{aligned}
```

- Mode-II（端到端）：聚合中同一 PSN 全部报文的成功被强制与最慢者同步；广播中受丢包影响的 rank 须分带宽重传，同时因同步性拖慢无损 rank——按乘性模型衰减（`min` 换为 `∏`）。

取 `r_j = r`、`F(r) = r` 简化（实际系统中 `F(r)` 可能劣于线性，因丢包触发拥塞控制降低发送速率/窗口）：

```math
\begin{aligned} \text{Mode-I / Mode-III}\quad T &\approx B\cdot r^{2(H-1)} \\
\text{Mode-II}\quad T &\approx B\cdot r^{2(H-1)(D-1)} \end{aligned}
```

Mode-II 对应乘性退化。

Mode-I/III 丢包容忍优于 Mode-II。实践中若部署无损二层（PFC/CBFC，`r ≈ 1`），三模式表现相近。

[返回目录](#目录)

## 10 回退与系统容错

运行 ETH+ 的分布式系统需处理运行时交换机、链路、rank 故障：

- 网络切片与故障转移：ETH+ 可作为网络切片运行（CommLib/IncEngine 实例与传统 CCL/交换机转发分离），并以传统 CCL（如 NCCL）为回退（fallback）；切换过程可经 MCCS (SIGCOMM'24) 类服务启用。
- 组级故障：ETH+ 自身以重初始化通信组处理故障（对齐 UEC 规范更新的做法）。控制平面在 all-or-nothing 资源锁定失败时触发回退（见[《控制平面（集群）》](02-cluster-control.md)）。
- 运行时成员故障和替换：需要 rank 沙箱化与运行时组成员变更，可应用 TrainMover (OSDI'26) 类机制。
- INC 不可用回退：资源不足、聚合树不完整或不可恢复故障时，回退至主机侧集合通信。

[返回目录](#目录)

## 11 安全与多租户隔离

- 空间隔离：不同通信组的槽位/上下文物理隔离（静态划分 SRAM，类 SwitchML/NetReduce 单层方案，ETH+ 扩展到多层 Clos）。同一物理端口在 EDT 模式下一般只服务一个组。
- 时间隔离：时间复用时按调度错峰（交换机内存按集合通信调用时分复用，见 [6.5 节](#65-组-psn-同步)），或经 FCFS 锁 + all-or-nothing 释放避免半占用（见[《控制平面（集群）》](02-cluster-control.md)）。
- 数据面校验：检查入向报文的完整性、连接归属、调用范围和窗口。丢弃损坏、跨组或不属于本次调用的报文。窗口内乱序按所选模式处理。生成或改写报文时按出向报文重新计算受影响的校验字段及 ICRC。
- 租户标识：组由 `tenant_id + job_id` 标识，IncEngine **MUST NOT** 跨组复用未释放的聚合槽（由控制平面保证，数据面以上下文隔离强制）。
- 数据通道安全沿用 RoCE 既有机制；控制信道安全见[《控制平面（集群）》](02-cluster-control.md)。

[返回目录](#目录)

## 12 与其他两份规范的接口

| 接口对端 | 内容 | 方向 |
| --- | --- | --- |
| [《控制平面（集群）》](02-cluster-control.md)（IncManager） | 组初始化时下发聚合树、上下文、端点、管道、各连接表/路由表表项、聚合缓冲地址；teardown 时删除 | 控制器 → IncEngine（经 IncAgent） |
| [《控制平面（集群）》](02-cluster-control.md) | 数据面异常上报：`GROUP_TIMEOUT`（重传超阈）、`CONTEXT_FAULT`（缓冲损坏）、计数快照 | IncEngine → 控制器 |
| [《控制平面（交换机）》](03-switch-control.md)（SONiC/SAI 风格） | 本规范定义的聚合器/算子流水线/查询表/管道在单台交换机上的配置对象模型与下发；本规范定义其协议语义，[《控制平面（交换机）》](03-switch-control.md)定义其配置 API | 配置面 ↔ IncEngine |
| RoCE / IBTA | 数据通道承载于标准 RoCEv2（Annex A17）；本规范仅约定 INC 对 BTH/ImmDt 字段的使用，不改 RoCE 线格式 | 数据面 |

[返回目录](#目录)

## 13 参考文献

1. EPIC: Abstraction and Polymorphism of In-Network Collectives on Ethernet（ACM SIGCOMM'26）
2. SwitchML: Scaling Distributed Machine Learning with In-Network Aggregation (NSDI'21)
3. ATP: In-network Aggregation for Multi-tenant Learning (NSDI'21)
4. Shuo Liu, Qiaoling Wang, Junyi Zhang, Wenfei Wu, Qinliang Lin, Yao Liu, Meng Xu, Marco Canini, Ray C. C. Cheung, Jianfei He. In-Network Aggregation with Transport Transparency for Distributed Training. ASPLOS 2023, Vol. 3, pp. 376–391. DOI: [10.1145/3582016.3582037](https://doi.org/10.1145/3582016.3582037).
5. SHARP: Scalable Hierarchical Aggregation and Reduction Protocol (ISC HPC 2020)
6. PANAMA: In-network Aggregation for Shared ML Clusters (MLSys'21)
7. Ultra Ethernet Consortium Specification 1.0 (2025) — INC / UET 章节
8. IBTA RoCEv2 (InfiniBand Architecture Specification Annex A17)
9. Yongji Wu, Yechen Xu, Jingrong Chen, Zhaodong Wang, Ying Zhang, Matthew Lentz, Danyang Zhuo. MCCS: A Service-based Approach to Collective Communication for Multi-Tenant Cloud. ACM SIGCOMM 2024, pp. 679–690. DOI: [10.1145/3651890.3672252](https://doi.org/10.1145/3651890.3672252). —— 通信库切片参考
10. TrainMover: An Interruption-Resilient Runtime for ML Training（OSDI'26）—— 系统容错参考。<https://www.usenix.org/conference/osdi26/presentation/lao>

[返回本册目录](#目录)　[三册总览](../README.md)　[下一册　控制平面（集群）](02-cluster-control.md)

Copyright © 2026 ETH+ Consortium. All rights reserved.
