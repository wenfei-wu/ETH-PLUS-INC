# 在网计算　第 2 册　控制平面（集群）

高通量以太网协议 v1.2　ETH+ In-Network Collective　2026年10月18日

[三册总览](../README.md)　[第 1 册 概况和数据平面](01-data-plane.md)　[第 3 册 控制平面（交换机）](03-switch-control.md)

**本册导读**　[控制器架构](#2-系统架构与整体工作流程)　[OpenINC](#3-openinc-子系统)　[网络管理](#4-网络管理子系统)　[系统稳健性](#6-系统稳健性)　[实现参考](#7-系统实现方法参考)

## 目录

- [插图索引](#插图索引)
- [1 范围与术语](#1-范围与术语)
- [2 系统架构与整体工作流程](#2-系统架构与整体工作流程)
- [3 OpenINC 子系统](#3-openinc-子系统)
- [4 网络管理子系统](#4-网络管理子系统)
- [5 用户策略子系统（参考设计）](#5-用户策略子系统参考设计)
- [6 系统稳健性](#6-系统稳健性)
- [7 系统实现方法参考](#7-系统实现方法参考)
- [8 安全与多租户隔离](#8-安全与多租户隔离)
- [9 参数与默认值](#9-参数与默认值)
- [10 与其他两份规范的接口](#10-与其他两份规范的接口)
- [11 参考文献](#11-参考文献)

## 插图索引

| 图号 | 内容 | 放大 |
| --- | --- | --- |
| [图 1](#图-1-系统组件与两类信道) | 控制信道与数据信道 | [SVG](../assets/figures/inc-2-01.svg) |
| [图 2](#图-2-incmanager-的四个子系统) | IncManager 子系统 | [SVG](../assets/figures/inc-2-02.svg) |
| [图 3](#图-3-系统初始化建连能力上报拓扑探索) | 建连与拓扑发现 | [SVG](../assets/figures/inc-2-03.svg) |
| [图 4](#图-4-通信组创建create-分配-gid各-rank-join双侧配置) | 创建与双侧配置 | [SVG](../assets/figures/inc-2-04.svg) |
| [图 5](#图-5-通信组销毁首个触发收齐回收先主机后交换机) | 销毁与逆序回收 | [SVG](../assets/figures/inc-2-05.svg) |

## 1 范围与术语

### 1.1 范围

本册规定在网计算（In-Network Collective，INC）系统的集群控制平面。内容包括控制器 IncManager 的子系统划分、IncManager 与主机侧通信库 CommLib 及交换机侧代理 IncAgent 之间的 OpenINC 协议，以及通信组从创建到销毁的工作流程。

**三册分工**：

| 册 | 规定内容 | 不规定 |
| --- | --- | --- |
| 第 1 册[《概况和数据平面》](01-data-plane.md) | 报文格式、三种模式的转发与聚合语义、查询表 / 上下文 / 资源块的抽象语义 | 抽象对象的配置方法 |
| 本册《控制平面（集群）》 | 抽象对象的配置责任方、协议及顺序；控制器内部子系统划分 | 抽象对象在芯片上的实现 |
| 第 3 册[《控制平面（交换机）》](03-switch-control.md) | 上述抽象在单台交换机上的配置对象模型与下发（SONiC / SAI 风格） | 集群级放置与分配 |

数据面报文语义、交换芯片实现和具体编程语言绑定超出本册范围。协议采用 RPC 接口和消息结构描述。[第 7 节](#7-系统实现方法参考)给出实现方法参考。

### 1.2 术语

| 术语 | 含义 |
| --- | --- |
| IncManager | 集中式控制器，由四个子系统构成（[2.2 节](#22-incmanager-的子系统)） |
| IncAgent | 交换机侧控制代理，维护本机 INC 抽象并与 IncManager 交互 |
| CommLib | 主机侧集合通信库，通信组的申请方与使用方，同时持有端侧状态 |
| OpenINC | 本册定义的控制协议，一套协议对两类对端：IncAgent 连接与 CommLib 连接 |
| IncTree | 一个通信组的聚合树，见[《概况和数据平面》2.2 节](01-data-plane.md#22-服务模型) |
| GID | 通信组全局标识，由 IncManager 分配 |
| 查询表 / 上下文 / 资源块 | 交换机上的三类可配置抽象，见 [3.1 节](#31-openinc-协议) |
| 物理状态 / 配置状态 / 视图状态 | 状态事件子系统存储的三类状态，见 [2.3 节](#23-incmanager-的状态) |
| 状态事件子系统 | IncManager 内唯一保存持久状态的子系统，兼作子系统间的消息总线，见 [2.2 节](#22-incmanager-的子系统) |
| 消息类型 | 子系统间总线消息的类型，按"工作流程前缀 + 语义名"命名（`INIT_NodeJoin`、`CRT_GroupCfg` …），见 [2.2 节](#22-incmanager-的子系统)定义二与 [7.2.2 节](#722-消息类型目录) |

[返回目录](#目录)

## 2 系统架构与整体工作流程

### 2.1 系统组件

#### 图 1 系统组件与两类信道

[![第 2 册图 1 · 控制信道与数据信道](../assets/figures/inc-2-01.svg)](../assets/figures/inc-2-01.svg)

[放大查看图 1（SVG）](../assets/figures/inc-2-01.svg) · [插图索引](#插图索引)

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
  % Top IncManager
  \node[ctrlbox, minimum width=4.4cm, minimum height=0.9cm, font=\sffamily\small\bfseries] (im) at (5.5, 5.85) {(1) IncManager};

  % Left Host box
  \draw[grpbox, line width=1pt] (0.0, 0.85) rectangle (4.3, 4.4);
  \node[font=\sffamily\small\bfseries, text=textCol, anchor=west] at (0.25, 4.05) {Host};
  \node[ctrlbox, minimum width=3.2cm, minimum height=0.8cm] (cl) at (2.15, 3.2) {(2) CommLib};
  \node[databox, minimum width=3.2cm, minimum height=0.8cm] (nic) at (2.15, 1.5) {RoCE NIC};
  \draw[solidarr, line width=0.95pt] (cl.south) -- (nic.north) node[midway, right=3pt, font=\ttfamily\footnotesize] {verbs};

  % Right Switch box
  \draw[grpbox, line width=1pt] (6.7, 0.85) rectangle (11.0, 4.4);
  \node[font=\sffamily\small\bfseries, text=textCol, anchor=west] at (6.95, 4.05) {Switch};
  \node[ctrlbox, minimum width=3.2cm, minimum height=0.8cm] (ia) at (8.85, 3.2) {(3) IncAgent};
  \node[databox, minimum width=3.2cm, minimum height=0.8cm] (ie) at (8.85, 1.5) {IncEngine};
  \draw[solidarr, line width=0.95pt] (ia.south) -- (ie.north) node[midway, right=3pt, font=\ttfamily\footnotesize] {SAI};

  % Control channels (a) and (b)
  \draw[solidbi, line width=1pt] ($(im.south)+(-1.1,0)$) -- ++(0,-0.45) -| (cl.north)
    node[pos=0.35, above=1pt, font=\sffamily\footnotesize] {(a) OpenINC};
  \draw[solidbi, line width=1pt] ($(im.south)+(1.1,0)$) -- ++(0,-0.45) -| (ia.north)
    node[pos=0.35, above=1pt, font=\sffamily\footnotesize] {(b) OpenINC};

  % Bottom data channel (4) RoCEv2
  \draw[solidbi, line width=1.1pt, draw=dataStroke] (nic.south) -- ++(0,-0.85) -| (ie.south)
    node[pos=0.25, fill=white, inner sep=4pt, font=\sffamily\footnotesize\bfseries, text=dataText] {(4) RoCEv2};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 1 的等宽原图</summary>

```text
                     ┌──────────────────────┐
                     │      IncManager      │  ......... (1)
                     └────┬────────────┬────┘
       (a)┌───────────────┘            └─────────────┐(b)
          │                                          │
┌─────────┼─────────┐                      ┌─────────┼─────────┐
│  Host   │         │                      │ Switch  │         │
│ ┌───────▼───────┐ │                      │ ┌───────▼───────┐ │
│ │    CommLib    │ │  .... (2)            │ │    IncAgent   │ │  .... (3)
│ └───────┬───────┘ │                      │ └───────┬───────┘ │
│         │ verbs   │                      │         │ SAI     │
│ ┌───────▼───────┐ │                      │ ┌───────▼───────┐ │
│ │    RoCE NIC   │ │                      │ │   IncEngine   │ │
│ └───────┬───────┘ │                      │ └───────┬───────┘ │
└─────────┼─────────┘                      └─────────┼─────────┘
          └───────────────── RoCEv2 ─────────────────┘            .... (4)
```

</details>

- **(1)** IncManager：集中式控制器，由四个子系统构成（[2.2 节](#22-incmanager-的子系统)）
- **(a)** CommLib 连接：建组/入组/离组申请，以及端侧配置下发（[3.3.5 节](#335-主机配置)）
- **(b)** IncAgent 连接：能力上报、LLDP 收发、规则下发、配置读取（[3.3.2](#332-交换机--主机能力上报)–[3.3.6 节](#336-节点配置读取)）
- **(2)** CommLib：主机侧通信库，持有通信组的端侧状态
- **(3)** IncAgent：交换机侧代理，维护本机查询表 / 上下文 / 资源块
- **(4)** RoCEv2 数据通道：见[《概况和数据平面》](01-data-plane.md)；IncAgent 到芯片见[《控制平面（交换机）》](03-switch-control.md)，本册均不涉及

**职责边界**：

| 组件 | 职责 | 不做 |
| --- | --- | --- |
| CommLib | 向应用提供集合通信原语；申请与销毁通信组；按 IncManager 下发的端侧配置建立 RDMA 连接与端侧窗口状态 | 放置决策 |
| IncAgent | 维护本机 INC 抽象（查询表规则、上下文、资源块）；上报能力与端口；按指令收发 LLDP；接收规则并经[《控制平面（交换机）》](03-switch-control.md)下发到芯片 | 自主决策（不支持 fail-standalone） |
| IncManager | 全局唯一决策者：收集拓扑与资源、接纳建组申请、计算放置与分配、下发规则并配置主机 | —— |

### 2.2 IncManager 的子系统

IncManager 由四个子系统构成：三个不保存持久状态的业务子系统（OpenINC 子系统、网络管理子系统、用户策略子系统），加一个只保存状态、只传递消息、不含业务逻辑的状态事件子系统。三个业务子系统之间不直接交互，一律经状态事件子系统读写状态或收发消息。

#### 图 2 IncManager 的四个子系统

[![第 2 册图 2 · IncManager 子系统](../assets/figures/inc-2-02.svg)](../assets/figures/inc-2-02.svg)

[放大查看图 2（SVG）](../assets/figures/inc-2-02.svg) · [插图索引](#插图索引)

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
}
\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  % Outer IncManager box
  \draw[grpbox, line width=1.1pt] (-0.35, 0.7) rectangle (14.4, 8.7);
  \node[font=\sffamily\normalsize\bfseries, text=textCol] at (7.025, 8.32) {IncManager};

  % Left 3 business subsystems
  \node[basebox, minimum width=5.6cm, minimum height=1.85cm, align=center] (pol) at (2.8, 6.75)
    {\textbf{(3) Policy Subsystem (pluggable)}\\[2pt]{\footnotesize\ttfamily placement + resource alloc}\\{\footnotesize\ttfamily EDT / spatial / temporal}};

  \node[basebox, minimum width=5.6cm, minimum height=1.85cm, align=center] (net) at (2.8, 4.35)
    {\textbf{(2) Network Management Subsystem}\\[2pt]{\footnotesize\ttfamily topology, rules, orchestration}\\{\footnotesize\ttfamily sole mediator, no state}};

  \node[databox, minimum width=5.6cm, minimum height=1.55cm, align=center] (oi) at (2.8, 1.95)
    {\textbf{(1) OpenINC Subsystem}\\[2pt]{\footnotesize\ttfamily connections only (no state r/w)}};

  % Right: State & Event Subsystem
  \draw[draw=ctrlStroke, fill=ctrlFill!55, rounded corners=3pt, line width=1pt] (8.7, 1.1) rectangle (14.0, 7.75);
  \node[font=\sffamily\small\bfseries, text=ctrlText] at (11.35, 7.4) {(4) State \& Event Subsystem};

  \node[draw=ctrlStroke, fill=white, rounded corners=2pt, line width=0.85pt, minimum width=4.75cm, align=left, inner sep=5pt, font=\ttfamily\scriptsize, text=textCol] (store) at (11.35, 4.85)
    {\textbf{PHY}\ \ PhysicalNode, NodePort, Link\\[3pt]
     \textbf{CFG}\ \ GroupRequest, IncTree, ...,\\
     \ \ \ \ \ HostRule\\[3pt]
     \textbf{VIEW} NodeRuleView, NodeSramView,\\
     \ \ \ \ \ LinkLoadView\\[3pt]
     \textbf{TXN}\ \ changesets};

  \node[ctrlbox, minimum width=4.75cm, minimum height=1.05cm, align=center] (bus) at (11.35, 1.95)
    {\textbf{MessageBus}\\{\footnotesize\ttfamily pub / sub}};

  % Arrows: Policy <-> State & Event
  \draw[solidarr] ($(pol.east)+(0, 0.55)$) -- ($(8.7, 7.3)$) node[midway, above=-1pt, font=\ttfamily\scriptsize] {read PHY, VIEW};
  \draw[solidarr] ($(pol.east)+(0, 0.0)$) -- ($(8.7, 6.75)$) node[midway, above=-1pt, font=\ttfamily\scriptsize] {write CFG txn};
  \draw[dashbi] ($(pol.east)+(0, -0.55)$) -- ($(8.7, 6.2)$) node[midway, above=-1pt, font=\ttfamily\scriptsize] {pub / sub};

  % Arrows: NetMgmt <-> State & Event
  \draw[solidarr] ($(net.east)+(0, 0.55)$) -- ($(8.7, 4.9)$) node[midway, above=-1pt, font=\ttfamily\scriptsize] {write PHY, CFG};
  \draw[solidarr] ($(net.east)+(0, 0.0)$) -- ($(8.7, 4.35)$) node[midway, above=-1pt, font=\ttfamily\scriptsize] {read CFG, TXN};
  \draw[dashbi] ($(net.east)+(0, -0.55)$) -- ($(8.7, 3.8)$) node[midway, above=-1pt, font=\ttfamily\scriptsize] {pub / sub};

  % Arrows: OpenINC <-> MessageBus ONLY
  \draw[dashbi] (oi.east) -- (bus.west) node[midway, above=1pt, font=\ttfamily\scriptsize] {pub / sub};

  % Bottom Southbound RPC
  \node[basebox, minimum width=6.4cm, minimum height=0.8cm] (peers) at (2.8, -0.95)
    {IncAgent (switch) \ / \ CommLib (host)};
  \draw[solidbi, line width=1pt] (oi.south) -- (peers.north) node[pos=0.72, right=5pt, font=\ttfamily\footnotesize] {OpenINC (RPC)};
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 2 的等宽原图</summary>

```text
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                        IncManager                                        │
│  ┌──────────────────────────────────────┐                  ┌──────────────────────────┐  │
│  │     Policy Subsystem (pluggable)     │─ read PHY,VIEW ─►│ State & Event Subsystem  │  │  .... (3)
│  │      placement + resource alloc      │─ write CFG txn ─►│  ┌────────────────────┐  │  │  .... (4)
│  │       EDT / spatial / temporal       │◄── pub / sub ───►│  │ PHY  PhysicalNode  │  │  │
│  └──────────────────────────────────────┘                  │  │      NodePort,Link │  │  │
│                                                            │  │ CFG  GroupRequest  │  │  │
│  ┌──────────────────────────────────────┐                  │  │      IncTree, ...  │  │  │  .... (2)
│  │     Network Management Subsystem     │─ write PHY,CFG ─►│  │      HostRule      │  │  │
│  │    topology, rules, orchestration    │─ read CFG,TXN ──►│  │ VIEW NodeRuleView  │  │  │
│  │       sole mediator, no state        │◄── pub / sub ───►│  │      NodeSramView  │  │  │
│  └──────────────────────────────────────┘                  │  │      LinkLoadView  │  │  │
│                                                            │  │ TXN  changesets    │  │  │  .... (1)
│  ┌──────────────────────────────────────┐                  │  └────────────────────┘  │  │
│  │          OpenINC Subsystem           │                  │  ┌────────────────────┐  │  │
│  │           connections only           │◄── pub / sub ───►│  │ MessageBus pub/sub │  │  │
│  └──────────────────┬───────────────────┘                  │  └────────────────────┘  │  │
│                     │                                      └──────────────────────────┘  │
└─────────────────────┼────────────────────────────────────────────────────────────────────┘
                      │ OpenINC (RPC)
                      ▼
           IncAgent (switch)   /   CommLib (host)
```

</details>

- **(1)** OpenINC 子系统：只维护连接与会话、收发协议消息，不读写任何状态（[第 3 节](#3-openinc-子系统)）
- **(2)** 网络管理子系统：拓扑合成、请求受理、规则生成与下发编排；不保存持久状态（[第 4 节](#4-网络管理子系统)）
- **(3)** 用户策略子系统：放置与资源分配算法（EDT / 空间复用 / 时间复用），可插拔；不保存持久状态（[第 5 节](#5-用户策略子系统参考设计)）
- **(4)** 状态事件子系统：唯一的持久状态存储 —— 物理（PHY）/ 配置（CFG）/ 视图（VIEW）三类状态与事务变更集（TXN），见 [2.3 节](#23-incmanager-的状态)；视图状态由本子系统在提交时自动派生，其他子系统不得写；同时提供消息总线（pub / sub），见 [7.2 节](#72-消息发布与订阅)；实现参考 [7.3 节](#73-持久状态存储redis-与-inc_db)

read / write = 状态读取 / 写入；pub / sub = 消息发布 / 订阅（两者的规范性定义见本节末）

OpenINC 子系统与用户策略子系统互不订阅对方的消息，一律经网络管理子系统中转

| 子系统 | 职责 | 持久状态 | 详见 |
| --- | --- | --- | --- |
| OpenINC 子系统 | 连接与会话管理、消息编解码、收发；把收到的协议消息转成总线消息发布，把订阅到的总线消息转成协议消息下发 | 无（仅连接态，也不读写状态） | [第 3 节](#3-openinc-子系统) |
| 网络管理子系统 | 据 OpenINC 子系统的消息合成拓扑并写入物理状态；受理建组 / 入组 / 离组请求并推进请求状态机；把配置状态变成设备规则并编排下发 | 无（一切状态经状态事件子系统读写） | [第 4 节](#4-网络管理子系统) |
| 用户策略子系统 | 放置与资源分配算法，可插拔；读物理状态与视图状态，把结果作为一个事务写入配置状态 | 无（纯算法） | [第 5 节](#5-用户策略子系统参考设计) |
| 状态事件子系统 | 存储全部持久状态（三类状态与事务变更集，派生视图状态），提供事务性读写接口；提供消息总线，供另三个子系统发布与订阅消息 | 全部 | [2.3 节](#23-incmanager-的状态)、[7.2](#72-消息发布与订阅)–[7.3 节](#73-持久状态存储redis-与-inc_db) |

子系统交互方式（规范性定义）。本册后文一律以下列两种方式描述子系统间的交互：

- 定义一：状态写入 / 读取。"写入 X 状态" / "读取 X 状态"（X ∈ {物理, 配置, 视图, 事务变更集}）指 OpenINC 子系统、网络管理子系统、用户策略子系统三者之一向状态事件子系统写入或读取状态。写入 **MUST** 在事务中进行，提交是唯一定序点；读取返回某个提交点上的一致快照。接口见 [2.3.5 节](#235-状态读写接口)。
- 定义二：消息通知。"子系统 A 通过 X 类型消息通知子系统 B" 指：A 向状态事件子系统发布（publish）类型为 X 的消息并附上消息上下文；B 向状态事件子系统订阅（subscribe）类型 X，从而获得该消息及其上下文。消息类型按"工作流程前缀 + 语义名"命名 —— `INIT_`（系统初始化，[2.4 节](#24-工作流程系统初始化)，如 `INIT_NodeJoin`）、`CRT_`（通信组创建，[2.5 节](#25-工作流程运行时通信组创建)，如 `CRT_GroupCfg`）、`DSTR_`（通信组销毁，[2.6 节](#26-工作流程运行时通信组销毁)）、`EXPT_`（运行时异常事件，[6.2 节](#62-故障检测和转移)）、`AUDIT_`（一致性检查，[6.1 节](#61-配置与状态一致性检查)）。全部消息类型及其上下文见 [7.2.2 节](#722-消息类型目录)的目录。

**两条约束**：

1. 三个业务子系统之间 **MUST NOT** 直接调用（不持有对方的句柄、不共享内存、不经旁路信道），所有交互只有上述两种方式；
2. 状态写入本身不产生消息。写入方若要让另一个子系统得知状态已变，**MUST** 显式发布消息，并在消息上下文中携带足以定位变更的键（`req_id`、`gid`、`txn_id` 等）；接收方据键读取状态。这样"何时通知、通知谁"完全由写入方决定，状态事件子系统不解释任何业务语义。

**子系统之间的交互一览**：

| 交互 | 方式 | 内容 | 定义于 |
| --- | --- | --- | --- |
| OpenINC → 网络管理 | 消息 | `INIT_NodeJoin/CapReply/LldpRecv`、`CRT_GidReq/GroupJoin/SwitchCfged/HostCfged`、`DSTR_GroupLeave/HostDeled/SwitchDeled`、`EXPT_NodeDiscon/PortStatus/NodeAsync`、`AUDIT_Reply` | [3.3](#33-子系统服务及工作流程)、[4.2.1](#421-网络管理子系统订阅-openinc-子系统的消息)、[7.2.2](#722-消息类型目录) |
| 网络管理 → OpenINC | 消息 | `INIT_CapReq/LldpSend`、`CRT_GidReply/SwitchCfg/HostCfg/GroupBuilt2`、`DSTR_HostDel/SwitchDel/GroupDeled2`、`AUDIT_Request` | [3.3](#33-子系统服务及工作流程)、[4.2.4](#424-网络管理子系统主动通知)、[7.2.2](#722-消息类型目录) |
| 网络管理 → 用户策略 | 消息 | `INIT_TopoChanged`、`CRT_GroupJoinN/GroupBuilt1`、`DSTR_GroupN/GroupDeled1`、`EXPT_PhyChange`、`AUDIT_Alert` | [4.2.4](#424-网络管理子系统主动通知)、[第 5 节](#5-用户策略子系统参考设计)、[7.2.2](#722-消息类型目录) |
| 用户策略 → 网络管理 | 消息 | `CRT_GroupCfg`、`DSTR_GroupDel`（"配置事务已提交，请下发"） | [4.2.3](#423-网络管理子系统订阅用户策略子系统的消息)、[第 5 节](#5-用户策略子系统参考设计)、[7.2.2](#722-消息类型目录) |
| 网络管理 ↔ 状态事件 | 状态读写 | 写物理状态、配置状态（请求与生命周期字段、oper 回填）；读配置状态与事务变更集 | [4.2.2](#422-网络管理子系统读写状态)、[2.3.5](#235-状态读写接口) |
| 用户策略 ↔ 状态事件 | 状态读写 | 读物理状态、视图状态、配置状态；写配置状态（一次放置一个事务） | [第 5 节](#5-用户策略子系统参考设计)、[2.3.5](#235-状态读写接口) |
| OpenINC ↔ 状态事件 | 仅消息 | 不读写任何状态 | [3.2](#32-子系统状态) |

### 2.3 IncManager 的状态

IncManager 的全部持久状态由状态事件子系统存储，其他三个子系统只经 [2.3.5 节](#235-状态读写接口)的接口读写。状态分三类，另加一份由状态事件子系统自动维护的事务变更集：

#### 2.3.1 三类状态概览

| 类别 | 谁写 | 谁读 | 持久化 | 含义 |
| --- | --- | --- | --- | --- |
| 物理状态 | 网络管理子系统（据 OpenINC 子系统的消息） | 用户策略子系统、网络管理子系统 | 是 | 设备及网络的实际状态 |
| 配置状态 | 用户策略子系统（一次放置的全部结果，一个事务）；网络管理子系统（`GroupRequest`、`IncTree.state` 等生命周期字段与 oper 回填字段） | 网络管理子系统、用户策略子系统 | 是 | 控制器指定的目标配置 |
| 视图状态 | 状态事件子系统（每次提交在同一事务内自动派生；任何子系统不得直接写） | 用户策略子系统、网络管理子系统 | 否（可重算） | 从前两者算出的聚合视角 |
| 事务变更集 | 状态事件子系统（每次提交自动记录，写入方不感知） | 网络管理子系统 | 是（有限期保留） | 一次事务提交涉及的变更 |

写权限 **MUST** 由状态事件子系统在提交时强制：用户策略子系统只能写配置状态；网络管理子系统可写物理状态与配置状态；视图状态只由状态事件子系统派生，任何子系统写入 **MUST** 被拒绝；OpenINC 子系统不写任何状态。

#### 2.3.2 物理状态数据结构

物理状态记录网络中实际存在的设备及其状态。设备提供权威数据，控制器记录观测结果。全部条目持久化保存。

##### PhysicalNode（物理节点）

每个已连接的交换机或主机一条。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `node_id` | uint32，主键 | 节点标识，IncManager 在首次建连时分配 |
| `type` | 枚举 `HOST` / `SWITCH` | 节点类型，决定其可用的能力字段与可下发的消息子集 |
| `uuid` | uint64 | 节点自报的稳定身份，用于断线重连时核对是否为同一节点 |
| `ports[]` | 引用 `NodePort` 列表 | 该节点的全部物理端口，随能力上报建立，逐条明细见下表 |
| `sram_total_bytes` | uint32 | 该交换机可供在网计算使用的 SRAM 总量；主机为 0 |
| `supported_modes` | 位掩码 | 支持的数据面模式（Mode-I / II / III），建组时取组内交集 |
| `supported_primitives` | 位掩码 | 支持的集合通信原语 |
| `supported_data_types` / `supported_reduce_ops` | 位掩码 | 支持的数据类型与规约算子，建组时同样取组内交集 |
| `reproducible_capable` | 布尔 | 是否支持可复现规约 |
| `sram_min_rb_bytes` / `sram_alignment` | uint32 | 资源块的最小粒度与对齐要求，`SramRange` 分配时的约束 |
| `payload_mtu_max` | uint32 | 单报文可承载的最大在网计算载荷，取组内交集定该组 MTU |
| `max_groups` / `max_endpoints` / `max_pipes` | uint32 | 该节点可承载的上下文、端点、管道数量上限，用于接纳控制 |
| `oper_state` | 枚举 `UP` / `DOWN` | 由连接状态与心跳维护，失联即置 `DOWN` |

##### NodePort（节点端口）

每个物理端口一条，随能力上报建立。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `node_id` + `port_id` | uint32 + uint32，联合主键 | 端口在全网的唯一定位 |
| `mac` | 6 字节 | 端口 MAC，LLDP 报文与规则匹配用 |
| `ip` | 4 字节 | 端口 IP，构成端点 `<IP, QP>` 的前半 |
| `speed_bps` | uint64 | 端口线速，链路带宽的上界 |
| `oper_state` | 枚举 `UP` / `DOWN` | 端口物理状态，由异步事件维护 |

##### Link（链路）

两个节点端口之间的一条物理连接，由 LLDP 探索合成。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `link_id` | uint64，主键 | 链路标识 |
| `endpoint_a` / `endpoint_b` | (`node_id`, `port_id`) 二元组 | 链路两端的节点端口，引用 `NodePort` |
| `bandwidth_bps` | uint64 | 链路带宽，取两端 `speed_bps` 的较小值 |
| `state` | 枚举 `UP` / `HALF` / `DOWN` | `UP` = 两个方向的 LLDP 都收到；`HALF` = 只有一个方向；`DOWN` = 超时未刷新 |
| `last_seen_ts` | uint64（纳秒） | 最近一次被 LLDP 刷新的时刻，老化判据 |

**两条规则**：

- `Link` **MUST** 由两个方向的 LLDP 上报交叉确认后才置 `UP`（[3.3.3 节](#333-拓扑探索)）；`HALF` 链路 **MUST NOT** 被策略子系统用作 IncTree 的边。
- `sram_total_bytes` 只记总量，已分配情况不在物理状态里而在视图状态。这条规则保证资源占用只有一个真值来源（配置状态），避免设备上报值与控制器账本互相矛盾。

#### 2.3.3 配置状态数据结构

配置状态记录控制器指定的目标配置，以控制器侧记录为准。全部条目持久化保存。用户策略子系统在事务内写入配置，GroupRequest、各对象的生命周期字段和 oper 回填字段由网络管理子系统写入（见[第 2.3.1 节](#231-三类状态概览)）。

##### GroupRequest（通信组请求）

每次建组、入组、离组各一条，是请求的状态机载体。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `req_id` | uint64，主键 | 请求标识 |
| `gid` | uint64，可空 | 关联的通信组；`CREATE` 请求在分配 GID 前为空 |
| `type` | 枚举 `CREATE` / `JOIN` / `LEAVE` | 请求类型，见 [2.5](#25-工作流程运行时通信组创建) 与 [2.6 节](#26-工作流程运行时通信组销毁) |
| `state` | 枚举 `PENDING` / `RESOLVED` / `DONE` / `FAILED` | `PENDING` 待策略处理；`RESOLVED` 策略已写配置；`DONE` 设备已确认；`FAILED` 失败 |
| `rank_id` | uint32，可空 | `JOIN` / `LEAVE` 请求的发起成员 |
| `join_params` | 结构体 | 建组参数：模式、原语、数据类型、规约算子、租户与作业标识 |
| `rpc_ctx` | 不透明句柄 | OpenINC 子系统持有的待回复 RPC 上下文 |
| `joined_count` / `expected_count` | uint32 | 已收到与应收到的成员数，收齐判据 |
| `reason_code` | uint32，可空 | 失败原因 |

##### IncTree（聚合树）

一个通信组一条。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `gid` | uint64，主键 | 通信组全局标识，由 IncManager 分配 |
| `policy_id` | uint32 | 采用的放置策略，见[第 5 节](#5-用户策略子系统参考设计) |
| `mode` / `primitive` / `data_type` / `reduce_op` | 枚举 | 数据面行为参数，组内所有节点 **MUST** 一致 |
| `tenant_id` / `job_id` | 字符串 | 租户与作业标识，配额与隔离依据 |
| `member_count` | uint32 | 成员总数，即应收到的 `JOIN` 数 |
| `state` | 枚举 `CREATED` / `JOINING` / `BUILDING` / `ACTIVE` / `TEARING` | 组的生命周期阶段 |
| `tree_nodes[]` | 引用 `TreeNode` 列表 | 该树在各物理节点上的全部落点，逐条明细见下表 |

##### TreeNode（树节点）

聚合树在某台物理节点上的落点。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `gid` + `tree_node_id` | 联合主键 | 树节点标识 |
| `node_id` | 引用 `PhysicalNode` | 该树节点落在哪台物理节点上 |
| `is_root` | 布尔 | 是否为该树的根 |
| `endpoints[]` | 引用 `Endpoint` 列表 | 该树节点在本物理节点上的全部端点 |
| `rules[]` | 引用 `LookupRule` 列表 | 该树节点在本物理节点上安装的查询表规则 |
| `sram_range` | 引用 `SramRange` | 该树节点在本物理节点上占用的一整块 SRAM 区间；块内划分见 `SramRange.layout[]` |

##### Endpoint（端点）

一条树边在某个节点上的一端，见[《概况和数据平面》2.2 节](01-data-plane.md#22-服务模型)。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `gid` + `tree_node_id` + `ep_id` | 联合主键 | 端点标识 |
| `node_id` / `port_id` | 引用物理对象 | 端点所在的节点与物理端口 |
| `qp` | uint32 | 该端点的 QP 号，与端口 IP 共同构成 `<IP, QP>`；主机端点由 CommLib 本地创建并上报，交换机虚拟端点由 IncManager 分配 |
| `psn_init` | uint32 | 初始包序号；Mode-II 和 Mode-III **MUST** 全组相同 |
| `send_state` / `recv_state` | 枚举 | 仅限 Mode-III，记录该端点到对端端点两个方向的连接状态：发送端 PSN 进度和接收端 ePSN 进度 |
| `rank_id` | uint32，可空 | 主机侧端点对应的成员编号 |

关于 `mr_addr` / `rkey`：本规范的数据面采用 Send/Recv Verb，端点无需向对端暴露内存区域，故 `Endpoint` 不含 `mr_addr` 与 `rkey` 两个字段（[《概况和数据平面》4.2 节](01-data-plane.md#42-通信组初始化与销毁)：组初始化无需分发 RDMA MR 地址与 rkey）。

若数据面改用 Read/Write Verb，则这两个概念 **MUST** 保留：在 `Endpoint` 上增加 `mr_addr`（uint64，对端可直接访问的内存区域基址）与 `rkey`（uint32，该区域的远程访问密钥），由各 rank 在 `CommunicatorJoin` 中随 `<IP, QP>` 一并上报（[2.5 节](#25-工作流程运行时通信组创建)），并经 `HostConfig` 分发给对端（[3.3.5 节](#335-主机配置)）；它们与 QP 号同理，只有端点本地知道，无法由 rank 0 代填。

##### TreeEdge（树边）

连接同一棵树上两个端点的逻辑边。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `gid` + `edge_id` | 联合主键 | 树边标识 |
| `ep_a` / `ep_b` | 引用 `Endpoint` | 边的两端，**MUST** 属于同一 `gid` |

##### LookupRule（查询表规则）

要安装到某节点查询表里的一条规则。字段与[《概况和数据平面》3.2 节](01-data-plane.md#32-交换机查询表)的查询表表项统一结构逐项对应。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `gid` + `node_id` + `rule_id` | 联合主键 | 规则标识；控制面用于管理与回收，数据面不感知 |
| `match_tuple` | (SIP, DIP, Dest-QP) | 头部匹配字段之一：标识入端点所在流的三元组 |
| `match_opcode` | `BTH.OpCode` 掩码 | 头部匹配字段之二：区分控制 / 数据 / ACK 报文 |
| `invocation` | (`primitive`, `operator`) | 调用：本次操作的原语与规约算子，由先行控制分组设定。实际路由选择还需结合目的 rank 或广播入向路径（[数据面 3.1 节](01-data-plane.md#31-报文格式)） |
| `class` | 枚举 `CTRL` / `UP_DATA` / `DOWN_DATA` / `DATA` / `ACK` / `NAK` | 类别：驱动数据面模块流水线走向；各模式只用其子集 |
| `ctx` / `ep` | 引用 `TreeNode`（即该节点上本组的上下文）/ 引用 `Endpoint` | 状态：该报文关联的本地上下文与入端点 |
| `fanin` | uint32，可空 | 扇入：聚合完成判定阈值；非聚合类流为空 |
| `outs` | 引用 `Endpoint` 列表 | 出端点：处理完成后的下一跳端点集合（含改写头部所需连接信息与出端口） |

除首行的联合主键外，其余各行即[数据面 3.2 节](01-data-plane.md#32-交换机查询表)规定的六个字段 —— 头部匹配（`match_tuple` 与 `match_opcode` 合为一项）、调用、类别、状态、扇入、出端点；`gid + node_id + rule_id` 是控制面为管理并发组与巡检额外引入的，不改变数据面语义。具体表项分类与示例随数据面各模式的相应小节给出：Mode-I 见其 [5.2 节](01-data-plane.md#52-数据结构rdma-缓冲管理)、Mode-II 见其 [6.2 节](01-data-plane.md#62-状态与查询表)、Mode-III 见其 [7.3 节](01-data-plane.md#73-状态与查询表)。

##### SramRange（资源块区间）

某节点上分配给某组的一整块连续 SRAM，与 `TreeNode.sram_range` 一一对应。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `gid` + `node_id` | 联合主键 | 区间标识；一个组在一个节点上至多一块 |
| `rb_id` | uint32 | 资源块编号，节点本地唯一；上下文经该编号的指针引用本块（[3.1.1 节](#311-协议要配置的交换机抽象)的间接层） |
| `offset_bytes` / `length_bytes` | uint64 | 整块区间在该节点 SRAM 中的起止 |
| `layout[]` | (type, 块内偏移, 长度) 列表 | 块内按数据面状态类型的再划分，`type` 取 `PAYLOAD` / `DEGREE` / `ARRIVED` |
| `oversubscribed` | 布尔 | 是否为时间复用的超订区间（[5.3 节](#53-策略三时间复用temporal-multiplexing)），决定是否允许与他组重叠 |

把一个组在一个节点上的 SRAM 收敛为一整块、块内再分段有两个好处：其一，重分配只需改上下文里的一个指针（[3.1.1 节](#311-协议要配置的交换机抽象)的间接层），不必逐段重绑；其二，节点级空闲空间与最大空洞（`NodeSramView`，[2.3.4 节](#234-视图状态数据结构)）按块统计即可，碎片度量与放置算法都随之简化。

##### HostRule（主机端侧规则）

一个成员在其主机上的端侧配置，对应 [3.3.5 节](#335-主机配置)下发的内容；OpenINC 子系统据其生成 HostConfig 协议消息（[7.1.3 节](#713-关键消息)）下发，两者字段一一对应。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `gid` + `rank_id` | 联合主键 | 成员标识 |
| `host_id` | 引用 `PhysicalNode` | 该成员所在主机 |
| `local_qp` / `psn_init` | uint32 | 本成员端点的 QP 与初始包序号 |
| `peer_switch_ep` | 引用 `Endpoint` | 首跳交换机侧的对端端点 |
| `window_w` / `array_n` | uint32 | 端侧消息窗口 `W` 与报文槽数 `N`。Mode-II/III 须满足 `N ≥ 2 × M × W`，见[数据面 6.8 节](01-data-plane.md#68-参数设置)与[7.9 节](01-data-plane.md#79-参数设置) |

引用完整性约束（**MUST** 由状态事件子系统在事务提交时强制，[2.3.5 节](#235-状态读写接口)）：

1. `TreeNode.node_id`、`Endpoint.node_id/port_id`、`HostRule.host_id` **MUST** 指向存在的物理对象；
2. `TreeEdge` 的两个端点 **MUST** 属于同一 `gid`；
3. 同一 `node_id` 上任意两个 `SramRange` **MUST NOT** 区间重叠，除非双方 `oversubscribed = true` 且属于同一租户（时间复用，[5.3 节](#53-策略三时间复用temporal-multiplexing)）；
4. 删除 `IncTree` **MUST** 级联删除其全部子对象；
5. `IncTree.state` 转 `ACTIVE` 前，`HostRule` 数量 **MUST** 等于 `member_count`。对 Mode-II 和 Mode-III，还 **MUST** 校验全部主机端点的 `psn_init` 与组内统一值一致，并在进入 ACTIVE 前完成端侧配置确认。

#### 2.3.4 视图状态数据结构

视图只读，由状态事件子系统在每次提交时于同一事务内与物理状态、配置状态一起更新（[7.3.2 节](#732-事务引用完整性与变更集)），订阅者不会看到二者不一致的中间态。

##### NodeRuleView（节点规则视图）

每个物理节点一条，键 `node_id`。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `rules[]` | 引用 `LookupRule` 列表 | 该节点上所有 `IncTree` 的规则并集 |
| `rule_count` | uint32 | 规则条数 |
| `capacity_used_ratio` | 浮点 | 已用规则数占该节点查询表容量上限的比例，供接纳控制参考 |

##### NodeSramView（节点 SRAM 视图）

每个物理节点一条，键 `node_id`。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `allocated_ranges[]` | 引用 `SramRange` 列表 | 该节点上已分配的全部区间 |
| `free_ranges[]` | (偏移, 长度) 列表 | 由 `PhysicalNode.sram_total_bytes` 与已分配区间算出的空洞 |
| `free_bytes` | uint64 | 空闲总量 |
| `largest_free_block` | uint64 | 最大连续空洞 —— 因 `SramRange` 按整块分配，这是可行性的直接判据 |
| `oversubscribed_bytes` | uint64 | 其中被超订区间占用的字节数（[5.3 节](#53-策略三时间复用temporal-multiplexing)） |

##### LinkLoadView（链路负载视图）

每条链路一条，键 `link_id`。

| 字段 | 存储类型 | 含义 |
| --- | --- | --- |
| `tree_edges[]` | 引用 `TreeEdge` 列表 | 经过该链路的全部树边 |
| `reserved_bps` | uint64 | 已被活跃组预留的带宽 |
| `available_bps` | uint64 | `Link.bandwidth_bps` 减去 `reserved_bps` |
| `path_width` | 浮点 | 可用带宽与可用 SRAM 容量的联合度量，供空间复用策略做联合优化（[5.2 节](#52-策略二空间复用spatial-multiplexing)） |

#### 2.3.5 状态读写接口

状态事件子系统对另三个子系统暴露三组接口。读为同步调用，返回一致快照；写以事务为单位；消息见 [7.2 节](#72-消息发布与订阅)。

```protobuf
// —— 状态事件子系统实现，网络管理子系统与用户策略子系统调用 ——
service StateReadService {
    rpc ReadPhysical (PhysicalQuery) returns (PhysicalSnapshot);  // 节点 / 端口 / 链路
    rpc ReadConfig   (ConfigQuery)   returns (ConfigSnapshot);    // 请求 / 组 / 树 / 端点 / 区间 / 主机
    rpc ReadView     (ViewQuery)     returns (ViewSnapshot);      // 三个视图
    rpc ReadTxn      (TxnId)         returns (Changeset);         // 某次提交的变更集
}

service StateWriteService {
    rpc BeginTxn  (WriterId)                    returns (TxnHandle);
    rpc Write     (TxnHandle, ObjectMutation[]) returns (Ack);
    rpc CommitTxn (TxnHandle)                   returns (CommitResult);   // 含 txn_id 或冲突原因
    rpc AbortTxn  (TxnHandle)                   returns (Ack);
}

service MessageBusService {                                          // 7.2 节
    rpc Publish   (MsgType, Context)            returns (Ack);
    rpc Subscribe (MsgType[])                   returns (stream Message);
}
```

**读**：

- 查询 **MAY** 带过滤条件（按 `gid`、`node_id`、`req_id`、租户等）；
- 返回的快照 **MUST** 是某个事务提交点上的一致视图，不得混合不同版本；
- 读取不加锁、不阻塞写入；读取方据快照计算，最终以写入事务的成功与否为准（乐观并发）。

写：`ObjectMutation` 携带 `op` 字段（`CREATE` / `UPDATE` / `DELETE`），`UPDATE` 用于在不重建对象的前提下更新可变字段（如 `GroupRequest.state`、`IncTree.state`、`Endpoint.qp`）。约束：

1. 写权限按 [2.3.1 节](#231-三类状态概览)：用户策略子系统试图写物理状态、任何子系统试图写视图状态 **MUST** 被拒绝；
2. 一次放置的全部结果（`IncTree`、`TreeNode`、`Endpoint`、`TreeEdge`、`LookupRule`、`SramRange`、`HostRule`）**MUST** 在同一个事务内写入；一次回收同理，**MUST** 在同一个事务内删除该组的全部对象；
3. `CommitTxn` 时状态事件子系统校验 [2.3.3 节](#233-配置状态数据结构)的全部引用完整性约束，任一不满足即整体失败并返回冲突原因；
4. 提交是唯一定序点 —— 提交前的中间状态对任何其他子系统不可见；提交成功即返回单调递增的 `txn_id`；
5. 提交不产生消息（[2.2 节](#22-incmanager-的子系统)约束 2）。写入方随后 **MUST** 自行发布消息（如 `CRT_GroupCfg`），并把 `txn_id` 放在消息上下文里。

事务变更集：每次成功提交，状态事件子系统 **MUST** 记录该事务的 `ObjectMutation[]` 及各对象的提交前镜像（`DELETE` 与 `UPDATE` 时），以 `txn_id` 为键保存；`ReadTxn` 据此返回"这次提交改了什么"。网络管理子系统靠它把用户策略子系统的一次放置 / 回收变成设备上的增量规则（[4.2.3 节](#423-网络管理子系统订阅用户策略子系统的消息)），无需比对整份配置。变更集 **SHOULD** 保留到关联的 `GroupRequest` 到达 `DONE` / `FAILED` 之后，至少保留 `TXN_RETAIN`（缺省 1 h，[第 9 节](#9-参数与默认值)）。

视图状态的派生：每次提交，状态事件子系统在同一事务内重算受影响的三个视图并落库（[7.3.2 节](#732-事务引用完整性与变更集)），视图与物理 / 配置状态之间不存在滞后；视图状态对所有子系统只读。

### 2.4 工作流程：系统初始化

1. 建连：IncAgent 与 CommLib 主动连接 IncManager，完成 Hello 版本协商（[3.3.1 节](#331-交换机--主机建连)）；OpenINC 子系统通过 `INIT_NodeJoin` 类型消息通知网络管理子系统；
2. 能力上报：网络管理子系统通过 `INIT_CapReq` 类型消息通知 OpenINC 子系统向该节点请求能力；各节点上报自身属性 —— 交换机报支持模式、SRAM 总量、端口列表，主机报网卡端口与可用 QP 资源（[3.3.2 节](#332-交换机--主机能力上报)）；OpenINC 子系统通过 `INIT_CapReply` 类型消息把上报内容交给网络管理子系统，后者写入物理状态（`PhysicalNode`、`NodePort`）；
3. 拓扑探索：网络管理子系统通过 `INIT_LldpSend` 类型消息逐端口驱动 OpenINC 子系统让节点发出 LLDP 报文，收报端经 OpenINC 协议上报，OpenINC 子系统通过 `INIT_LldpRecv` 类型消息交给网络管理子系统，后者合成链路并写入物理状态（`Link`）（[3.3.3 节](#333-拓扑探索)）；
4. 就绪：物理状态收敛后，网络管理子系统通过 `INIT_TopoChanged` 类型消息通知用户策略子系统，IncManager 开始受理建组请求；用户策略子系统随后读取物理状态即得到完整拓扑。

#### 图 3 系统初始化：建连、能力上报、拓扑探索

主机与交换机各自发起建连。两侧并列的同类请求及响应在图中分行列出。

[![第 2 册图 3 · 建连与拓扑发现](../assets/figures/inc-2-03.svg)](../assets/figures/inc-2-03.svg)

[放大查看图 3（SVG）](../assets/figures/inc-2-03.svg) · [插图索引](#插图索引)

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
  actorbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum width=2.4cm, minimum height=0.72cm, font=\sffamily\small\bfseries},
  lifeline/.style={draw=grpStroke, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.9pt, ->, shorten >=0.8pt, shorten <=0.5pt},
  dasharr/.style={draw=lineCol, line width=0.85pt, dashed, ->, shorten >=0.8pt, shorten <=0.5pt},
  msglabel/.style={font=\ttfamily\scriptsize, text=textCol, fill=white, inner xsep=2.5pt, inner ysep=1.2pt, above=1.5pt},
  notepill/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=0.8pt, font=\ttfamily\scriptsize, inner xsep=4.5pt, inner ysep=2.5pt},
  stepmark/.style={anchor=west, font=\sffamily\footnotesize\bfseries, text=ctrlText},
}

\newcommand{\xComm}{0}
\newcommand{\xOpen}{3.6}
\newcommand{\xNet}{7.2}
\newcommand{\xPol}{10.8}
\newcommand{\xAgent}{14.4}
\newcommand{\xStep}{16.0}

\newcommand{\seqmsg}[4]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \draw[solidarr] (#2, \ry) -- (#3, \ry) node[midway, msglabel] {#4};%
}
\newcommand{\seqreply}[4]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \draw[dasharr] (#2, \ry) -- (#3, \ry) node[midway, msglabel] {#4};%
}
\newcommand{\seqfanout}[4]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \fill[lineCol] (\xOpen, \ry) circle (1.5pt);%
  \draw[solidarr] (\xOpen, \ry) -- (#2, \ry) node[midway, msglabel] {#4};%
  \draw[solidarr] (\xOpen, \ry) -- (#3, \ry) node[midway, msglabel] {#4};%
}
\newcommand{\seqfanin}[4]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \draw[dasharr] (#2, \ry) -- (\xOpen, \ry) node[midway, msglabel] {#4};%
  \draw[dasharr] (#3, \ry) -- (\xOpen, \ry) node[midway, msglabel] {#4};%
}
\newcommand{\seqnote}[3]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \node[notepill] at (#2, \ry) {#3};%
}
\newcommand{\seqstep}[2]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \node[stepmark] at (\xStep, \ry) {#2};%
}

\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  \def\yBot{-12.22}

  % Top & bottom actor boxes and lifelines
  \foreach \x/\lbl [count=\i] in {0/CommLib, 3.6/OpenINC, 7.2/NetMgmt, 10.8/Policy, 14.4/IncAgent} {
    \node[actorbox] (top-\i) at (\x, 0) {\lbl};
    \node[actorbox] (bot-\i) at (\x, \yBot) {\lbl};
    \draw[lifeline] (top-\i.south) -- (bot-\i.north);
  }

  % Sequence rows (16 rows)
  \seqmsg{1}{\xAgent}{\xOpen}{connect+Hello}             \seqstep{1}{(1)}
  \seqmsg{2}{\xComm}{\xOpen}{connect+Hello}
  \seqmsg{3}{\xOpen}{\xNet}{INIT\_NodeJoin}              \seqstep{3}{(2)}
  \seqmsg{4}{\xNet}{\xOpen}{INIT\_CapReq}
  \seqfanout{5}{\xComm}{\xAgent}{CapabilityReq}
  \seqfanin{6}{\xComm}{\xAgent}{CapabilityReply}
  \seqreply{7}{\xOpen}{\xNet}{INIT\_CapReply}
  \seqnote{8}{\xNet}{write PHY}                          \seqstep{8}{(3)}
  \seqmsg{9}{\xNet}{\xOpen}{INIT\_LldpSend}
  \seqfanout{10}{\xComm}{\xAgent}{EmitLldp(port)}
  \seqnote{11}{\xAgent}{LLDP out}
  \seqfanin{12}{\xComm}{\xAgent}{LldpReceived}           \seqstep{12}{(4)}
  \seqmsg{13}{\xOpen}{\xNet}{INIT\_LldpRecv}
  \seqnote{14}{\xNet}{write PHY (Link)}                  \seqstep{14}{(5)}
  \seqmsg{15}{\xNet}{\xPol}{INIT\_TopoChanged}           \seqstep{15}{(6)}
  \seqnote{16}{\xPol}{read PHY}
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 3 的等宽原图</summary>

```text
CommLib               OpenINC               NetMgmt               Policy               IncAgent
   │                     │                     │                     │                     │
   │                     │◄──────────────────────── connect+Hello ─────────────────────────│  .. (1)
   │── connect+Hello ───►│                     │                     │                     │
   │                     │── INIT_NodeJoin ───►│                     │                     │  .. (2)
   │                     │◄─── INIT_CapReq ────│                     │                     │
   │◄────────────────────│──────────────────────── CapabilityReq ─────────────────────────►│
   │────────────────────►│◄─────────────────────── CapabilityReply ────────────────────────│
   │                     │── INIT_CapReply ───►│                     │                     │
   │                     │                     │ write PHY           │                     │  .. (3)
   │                     │◄── INIT_LldpSend ───│                     │                     │
   │◄────────────────────│──────────────────────── EmitLldp(port) ────────────────────────►│
   │                     │                     │                     │                     │ LLDP out
   │────────────────────►│◄───────────────────────── LldpReceived ─────────────────────────│  .. (4)
   │                     │── INIT_LldpRecv ───►│                     │                     │
   │                     │                     │ write PHY (Link)    │                     │  .. (5)
   │                     │                     │─ INIT_TopoChanged ─►│                     │  .. (6)
   │                     │                     │                     │ read PHY            │
   │                     │                     │                     │                     │
```

</details>

- **(1)** 交换机与主机节点主动连接 IncManager，完成 Hello 版本协商（[3.3.1 节](#331-交换机--主机建连)）
- **(2)** OpenINC 子系统只把建连事实转成 `INIT_NodeJoin` 消息，不做任何判断
- **(3)** 网络管理子系统据 `INIT_CapReply` 写入物理状态（PhysicalNode、NodePort），主机 / 交换机都参与（[3.3.2 节](#332-交换机--主机能力上报)）
- **(4)** 对端节点端口收到 LLDP 后经 OpenINC 协议上报，主机 / 交换机都参与（[3.3.3 节](#333-拓扑探索)）
- **(5)** 双向都收到才合成一条 UP 链路，写入物理状态（Link）
- **(6)** 物理状态收敛后以 `INIT_TopoChanged` 通知用户策略子系统，IncManager 开始受理建组请求；用户策略子系统随后读取物理状态即可得到完整拓扑

消息类型：`INIT_NodeJoin` 节点已建连 · `INIT_CapReq` 请求能力上报 · `INIT_CapReply` 能力已上报 · `INIT_LldpSend` 请求发出 LLDP · `INIT_LldpRecv` 收到 LLDP · `INIT_TopoChanged` 物理状态已收敛

write / read = 对状态事件子系统内持久状态的写入 / 读取；消息箭头 = 发布方 → 订阅方（[2.2 节](#22-incmanager-的子系统)定义）

时序图约定（[图 3](#图-3-系统初始化建连能力上报拓扑探索)–[图 5](#图-5-通信组销毁首个触发收齐回收先主机后交换机) 通用）：`read` / `write` 指对状态事件子系统内持久状态的读取 / 写入；带消息类型的箭头由发布方指向订阅方，经状态事件子系统转发；图中一律隐去状态事件子系统。

### 2.5 工作流程：运行时通信组创建

**采用 Create + Join 两阶段**：

1. 建组（一次）：任一成员（约定 rank 0）调用 `CommunicatorCreate`，携带成员规模、模式、原语、租户与作业标识。OpenINC 子系统通过 `CRT_GidReq` 类型消息通知网络管理子系统；后者分配 GID、写入配置状态（`GroupRequest(CREATE)`、`IncTree(CREATED)`），再通过 `CRT_GidReply` 类型消息让 OpenINC 子系统回复。

   GID **MUST** 由 IncManager 分配而非应用预设 —— 它同时承担全局唯一性与接纳控制（配额、能力交集、模式一致性）。

2. 入组（每成员各一次）：应用经其自有带外通道（PMI、NCCL bootstrap 等，本册不规定）把 GID 分发给全部 rank；每个 rank 各调用一次 CommunicatorJoin(gid, 自身端点信息)。OpenINC 子系统对每个 Join 通过 `CRT_GroupJoin` 类型消息通知网络管理子系统，后者逐个写入配置状态（`GroupRequest(JOIN)`，`joined_count += 1`）。

   每个 rank 均须自行发起 Join。端点的 QP 号在主机本地创建 QP 后确定，须由该端点上报，rank 0 无法代填。

   关于 RDMA MR：本规范的数据面采用 Send/Recv Verb，故组初始化无需分发 MR 的 `mr_addr` 与 `rkey`（[《概况和数据平面》4.2 节](01-data-plane.md#42-通信组初始化与销毁)），端点信息只含 `<IP, QP>`。若数据面改用 Read/Write Verb，则 `mr_addr` / `rkey` 这两个概念必须保留 —— 它们与 QP 号同理只有端点本地知道，同样 **MUST** 由各 rank 经 `CommunicatorJoin` 上报，并经 `HostConfig` 分发给对端（[2.3.3 节](#233-配置状态数据结构) `Endpoint` 后的注）。

3. 放置：网络管理子系统收齐全部 `N` 个 Join 后才通过 `CRT_GroupJoinN` 类型消息请求用户策略子系统放置；超过 `GROUP_JOIN_TIMEOUT`（缺省 30 s）未收齐则整组失败、回收已占资源。用户策略子系统读取物理状态与视图状态，计算放置与分配，把全部结果作为一个事务写入配置状态，再通过 `CRT_GroupCfg` 类型消息（上下文含 `txn_id`）通知网络管理子系统。
4. 两侧都要配置：网络管理子系统读取该事务的变更集，生成交换机规则与主机配置；随后通过 `CRT_SwitchCfg` 类型消息逐节点、逐类别驱动 OpenINC 子系统安装交换机规则（[3.3.4 节](#334-交换机规则下发)），通过 `CRT_HostCfg` 类型消息逐主机下发端侧配置（[3.3.5 节](#335-主机配置)）；两者的结果分别以 `CRT_SwitchCfged`、`CRT_HostCfged` 类型消息回流。全部确认后网络管理子系统写入配置状态（`GroupRequest = DONE`、`IncTree = ACTIVE`），通过 `CRT_GroupBuilt1` 类型消息通知用户策略子系统，通过 `CRT_GroupBuilt2` 类型消息让 OpenINC 子系统对各 rank 的 Join 返回成功。

#### 图 4 通信组创建：Create 分配 GID、各 rank Join、双侧配置

[![第 2 册图 4 · 创建与双侧配置](../assets/figures/inc-2-04.svg)](../assets/figures/inc-2-04.svg)

[放大查看图 4（SVG）](../assets/figures/inc-2-04.svg) · [插图索引](#插图索引)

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
  actorbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum width=2.4cm, minimum height=0.72cm, font=\sffamily\small\bfseries},
  lifeline/.style={draw=grpStroke, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.9pt, ->, shorten >=0.8pt, shorten <=0.5pt},
  dasharr/.style={draw=lineCol, line width=0.85pt, dashed, ->, shorten >=0.8pt, shorten <=0.5pt},
  msglabel/.style={font=\ttfamily\scriptsize, text=textCol, fill=white, inner xsep=2.5pt, inner ysep=1.2pt, above=1.5pt},
  notepill/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=0.8pt, font=\ttfamily\scriptsize, inner xsep=4.5pt, inner ysep=2.5pt},
  stepmark/.style={anchor=west, font=\sffamily\footnotesize\bfseries, text=ctrlText},
}

\newcommand{\xComm}{0}
\newcommand{\xOpen}{3.6}
\newcommand{\xNet}{7.2}
\newcommand{\xPol}{10.8}
\newcommand{\xAgent}{14.4}
\newcommand{\xStep}{16.0}

\newcommand{\seqmsg}[4]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \draw[solidarr] (#2, \ry) -- (#3, \ry) node[midway, msglabel] {#4};%
}
\newcommand{\seqreply}[4]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \draw[dasharr] (#2, \ry) -- (#3, \ry) node[midway, msglabel] {#4};%
}
\newcommand{\seqnote}[3]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \node[notepill] at (#2, \ry) {#3};%
}
\newcommand{\seqstep}[2]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \node[stepmark] at (\xStep, \ry) {#2};%
}

\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  \def\yBot{-20.38}

  % Top & bottom actor boxes and lifelines
  \foreach \x/\lbl [count=\i] in {0/CommLib, 3.6/OpenINC, 7.2/NetMgmt, 10.8/Policy, 14.4/IncAgent} {
    \node[actorbox] (top-\i) at (\x, 0) {\lbl};
    \node[actorbox] (bot-\i) at (\x, \yBot) {\lbl};
    \draw[lifeline] (top-\i.south) -- (bot-\i.north);
  }

  % Sequence rows (28 rows)
  \seqmsg{1}{\xComm}{\xOpen}{CommCreate}                 \seqstep{1}{(1)}
  \seqmsg{2}{\xOpen}{\xNet}{CRT\_GidReq}
  \seqnote{3}{\xNet}{write CFG (GID)}                    \seqstep{3}{(2)}
  \seqreply{4}{\xNet}{\xOpen}{CRT\_GidReply}
  \seqreply{5}{\xOpen}{\xComm}{Reply(GID)}
  \seqnote{6}{\xComm}{bcast GID (OOB)}
  \seqmsg{7}{\xComm}{\xOpen}{Join(gid,ep) xN}            \seqstep{7}{(3)}
  \seqmsg{8}{\xOpen}{\xNet}{CRT\_GroupJoin xN}
  \seqnote{9}{\xNet}{write CFG (Join)}
  \seqnote{10}{\xNet}{wait all N}                        \seqstep{10}{(4)}
  \seqmsg{11}{\xNet}{\xPol}{CRT\_GroupJoinN}
  \seqnote{12}{\xPol}{read PHY, VIEW}                    \seqstep{12}{(5)}
  \seqnote{13}{\xPol}{placement+alloc}
  \seqnote{14}{\xPol}{write CFG txn}                     \seqstep{14}{(6)}
  \seqmsg{15}{\xPol}{\xNet}{CRT\_GroupCfg}
  \seqnote{16}{\xNet}{read TXN, build}                   \seqstep{16}{(7)}
  \seqmsg{17}{\xNet}{\xOpen}{CRT\_SwitchCfg}             \seqstep{17}{(8)}
  \seqmsg{18}{\xOpen}{\xAgent}{install rules}
  \seqreply{19}{\xAgent}{\xOpen}{ack}
  \seqreply{20}{\xOpen}{\xNet}{CRT\_SwitchCfged}
  \seqmsg{21}{\xNet}{\xOpen}{CRT\_HostCfg}               \seqstep{21}{(9)}
  \seqmsg{22}{\xOpen}{\xComm}{HostConfig}
  \seqreply{23}{\xComm}{\xOpen}{HostConfigAck}
  \seqreply{24}{\xOpen}{\xNet}{CRT\_HostCfged}
  \seqnote{25}{\xNet}{write CFG (DONE)}                  \seqstep{25}{(10)}
  \seqmsg{26}{\xNet}{\xPol}{CRT\_GroupBuilt1}
  \seqmsg{27}{\xNet}{\xOpen}{CRT\_GroupBuilt2}
  \seqreply{28}{\xOpen}{\xComm}{JoinReply xN}            \seqstep{28}{(11)}
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 4 的等宽原图</summary>

```text
CommLib               OpenINC               NetMgmt               Policy               IncAgent
   │                     │                     │                     │                     │
   │──── CommCreate ────►│                     │                     │                     │  .. (1)
   │                     │──── CRT_GidReq ────►│                     │                     │
   │                     │                     │ write CFG (GID)     │                     │  .. (2)
   │                     │◄─── CRT_GidReply ───│                     │                     │
   │◄──── Reply(GID) ────│                     │                     │                     │
   │ bcast GID (OOB)     │                     │                     │                     │
   │─ Join(gid,ep) xN ──►│                     │                     │                     │  .. (3)
   │                     │─ CRT_GroupJoin xN ─►│                     │                     │
   │                     │                     │ write CFG (Join)    │                     │
   │                     │                     │ wait all N          │                     │  .. (4)
   │                     │                     │── CRT_GroupJoinN ──►│                     │
   │                     │                     │                     │ read PHY, VIEW      │  .. (5)
   │                     │                     │                     │ placement+alloc     │
   │                     │                     │                     │ write CFG txn       │  .. (6)
   │                     │                     │◄─── CRT_GroupCfg ───│                     │
   │                     │                     │ read TXN, build     │                     │  .. (7)
   │                     │◄── CRT_SwitchCfg ───│                     │                     │  .. (8)
   │                     │──────────────────────── install rules ─────────────────────────►│
   │                     │◄───────────────────────────── ack ──────────────────────────────│
   │                     │─ CRT_SwitchCfged ──►│                     │                     │
   │                     │◄─── CRT_HostCfg ────│                     │                     │  .. (9)
   │◄──── HostConfig ────│                     │                     │                     │
   │── HostConfigAck ───►│                     │                     │                     │
   │                     │── CRT_HostCfged ───►│                     │                     │
   │                     │                     │ write CFG (DONE)    │                     │  .. (10)
   │                     │                     │─ CRT_GroupBuilt1 ──►│                     │
   │                     │◄─ CRT_GroupBuilt2 ──│                     │                     │
   │◄─── JoinReply xN ───│                     │                     │                     │  .. (11)
   │                     │                     │                     │                     │
```

</details>

- **(1)** 任一成员（约定 rank 0）调 CommunicatorCreate，OpenINC 子系统以 `CRT_GidReq` 通知网络管理子系统
- **(2)** 网络管理子系统分配 GID，写入配置状态（GroupRequest(CREATE)、IncTree(CREATED)），以 `CRT_GidReply` 让 OpenINC 子系统回复
- **(3)** 应用经自有带外通道广播 GID 后，每个 rank 各调一次 CommunicatorJoin，上报自己的 `<IP, QP>` —— QP 号只有端点本地知道，rank 0 无从代填
- **(4)** 每个 Join 写一次配置状态（GroupRequest(JOIN)）；收齐全部 N 个才以 `CRT_GroupJoinN` 请求放置；未收齐则 `GROUP_JOIN_TIMEOUT` 后整组失败
- **(5)** 用户策略子系统读取物理状态与视图状态（[第 5 节](#5-用户策略子系统参考设计)）
- **(6)** 放置与分配结果作为一个事务整体写入配置状态（[2.3.5 节](#235-状态读写接口)），得到 `txn_id`，随 `CRT_GroupCfg` 交给网络管理子系统
- **(7)** 网络管理子系统读取该事务的变更集，生成交换机规则与主机配置（[4.2.3 节](#423-网络管理子系统订阅用户策略子系统的消息)）
- **(8)** `CRT_SwitchCfg` 按资源块 / 上下文 / 端点 / 查询表四类、逐节点各发一条，OpenINC 子系统按收到次序安装（[3.3.4 节](#334-交换机规则下发)）；每条结果以 `CRT_SwitchCfged` 回流
- **(9)** `CRT_HostCfg` 逐主机各发一条：首跳交换机端点、本 rank 的 QP 与初始 PSN、端侧窗口 W/N（[3.3.5 节](#335-主机配置)）；CommLib 回执经 `CRT_HostCfged` 回流
- **(10)** 交换机规则与全部主机配置都确认后写入配置状态（GroupRequest=DONE、IncTree=ACTIVE），以 `CRT_GroupBuilt1` 通知用户策略子系统；任一失败则逆序回滚整组，`CRT_GroupBuilt1` 携带 FAILED
- **(11)** 以 `CRT_GroupBuilt2` 让 OpenINC 子系统对每个 rank 的 Join 各回一次成功

各 `CRT_*` 消息的含义与上下文见 [7.2.2 节](#722-消息类型目录)

### 2.6 工作流程：运行时通信组销毁

**销毁同样是集合操作，采用"首个触发、收齐回收"两段式**：

1. 任一成员调用 `CommunicatorLeave(gid)`，OpenINC 子系统通过 `DSTR_GroupLeave` 类型消息通知网络管理子系统；后者写入配置状态把 `IncTree.state` 置为 `TEARING`，IncManager 停止为该组受理配置变更；
2. 收齐全部成员的 Leave 后（每个 Leave 都写一次 `GroupRequest(LEAVE)`），网络管理子系统才通过 `DSTR_GroupN` 类型消息请求用户策略子系统回收。超过 `GROUP_LEAVE_TIMEOUT`（缺省 30 s）未收齐，或成员被判定失联时，IncManager **MAY** 单方面回收，防止资源永久泄漏；
3. 用户策略子系统读取配置状态得到该组全部对象，计算回收方案，在一个事务内删除该组的全部配置状态对象，通过 `DSTR_GroupDel` 类型消息（含 `txn_id`）通知网络管理子系统；后者读取该事务的变更集（含被删对象的提交前镜像）生成删除操作；
4. 回收顺序 **MUST** 与安装相反，且先主机后交换机 —— 网络管理子系统先通过 `DSTR_HostDel` 类型消息让 CommLib 拆 QP、释放端侧状态（结果经 `DSTR_HostDeled` 回流），再通过 `DSTR_SwitchDel` 类型消息按类别逆序删交换机规则（结果经 `DSTR_SwitchDeled` 回流）。反序会导致端侧继续发包而交换机已无对应上下文；
5. 全部确认后网络管理子系统写入配置状态（`GroupRequest(LEAVE) = DONE`）并释放 GID，通过 `DSTR_GroupDeled1` 类型消息通知用户策略子系统，通过 `DSTR_GroupDeled2` 类型消息让 OpenINC 子系统对各 rank 的 Leave 各回一次。

#### 图 5 通信组销毁：首个触发、收齐回收、先主机后交换机

[![第 2 册图 5 · 销毁与逆序回收](../assets/figures/inc-2-05.svg)](../assets/figures/inc-2-05.svg)

[放大查看图 5（SVG）](../assets/figures/inc-2-05.svg) · [插图索引](#插图索引)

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
  actorbox/.style={draw=ctrlStroke, fill=ctrlFill, text=ctrlText, rounded corners=2pt, line width=1pt, align=center, minimum width=2.4cm, minimum height=0.72cm, font=\sffamily\small\bfseries},
  lifeline/.style={draw=grpStroke, line width=0.8pt},
  solidarr/.style={draw=lineCol, line width=0.9pt, ->, shorten >=0.8pt, shorten <=0.5pt},
  dasharr/.style={draw=lineCol, line width=0.85pt, dashed, ->, shorten >=0.8pt, shorten <=0.5pt},
  msglabel/.style={font=\ttfamily\scriptsize, text=textCol, fill=white, inner xsep=2.5pt, inner ysep=1.2pt, above=1.5pt},
  notepill/.style={draw=dataStroke, fill=dataFill, text=dataText, rounded corners=2pt, line width=0.8pt, font=\ttfamily\scriptsize, inner xsep=4.5pt, inner ysep=2.5pt},
  stepmark/.style={anchor=west, font=\sffamily\footnotesize\bfseries, text=ctrlText},
}

\newcommand{\xComm}{0}
\newcommand{\xOpen}{3.6}
\newcommand{\xNet}{7.2}
\newcommand{\xPol}{10.8}
\newcommand{\xAgent}{14.4}
\newcommand{\xStep}{16.0}

\newcommand{\seqmsg}[4]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \draw[solidarr] (#2, \ry) -- (#3, \ry) node[midway, msglabel] {#4};%
}
\newcommand{\seqreply}[4]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \draw[dasharr] (#2, \ry) -- (#3, \ry) node[midway, msglabel] {#4};%
}
\newcommand{\seqnote}[3]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \node[notepill] at (#2, \ry) {#3};%
}
\newcommand{\seqstep}[2]{%
  \pgfmathsetmacro{\ry}{-1.08 - (#1-1)*0.68}%
  \node[stepmark] at (\xStep, \ry) {#2};%
}

\begin{document}

\begin{tikzpicture}[x=1cm, y=1cm]
  \def\yBot{-16.98}

  % Top & bottom actor boxes and lifelines
  \foreach \x/\lbl [count=\i] in {0/CommLib, 3.6/OpenINC, 7.2/NetMgmt, 10.8/Policy, 14.4/IncAgent} {
    \node[actorbox] (top-\i) at (\x, 0) {\lbl};
    \node[actorbox] (bot-\i) at (\x, \yBot) {\lbl};
    \draw[lifeline] (top-\i.south) -- (bot-\i.north);
  }

  % Sequence rows (23 rows)
  \seqmsg{1}{\xComm}{\xOpen}{Leave (first)}              \seqstep{1}{(1)}
  \seqmsg{2}{\xOpen}{\xNet}{DSTR\_GroupLeave}
  \seqnote{3}{\xNet}{write CFG (TEAR)}
  \seqmsg{4}{\xComm}{\xOpen}{Leave xN-1}                 \seqstep{4}{(2)}
  \seqmsg{5}{\xOpen}{\xNet}{DSTR\_GroupLeave xN}
  \seqnote{6}{\xNet}{write CFG (LEAVE)}
  \seqmsg{7}{\xNet}{\xPol}{DSTR\_GroupN}                 \seqstep{7}{(3)}
  \seqnote{8}{\xPol}{read CFG}
  \seqnote{9}{\xPol}{write CFG txn}                      \seqstep{9}{(4)}
  \seqmsg{10}{\xPol}{\xNet}{DSTR\_GroupDel}
  \seqnote{11}{\xNet}{read TXN, build}                   \seqstep{11}{(5)}
  \seqmsg{12}{\xNet}{\xOpen}{DSTR\_HostDel}              \seqstep{12}{(6)}
  \seqmsg{13}{\xOpen}{\xComm}{HostConfig DEL}
  \seqreply{14}{\xComm}{\xOpen}{Ack}
  \seqreply{15}{\xOpen}{\xNet}{DSTR\_HostDeled}
  \seqmsg{16}{\xNet}{\xOpen}{DSTR\_SwitchDel}            \seqstep{16}{(7)}
  \seqmsg{17}{\xOpen}{\xAgent}{del (reverse)}
  \seqreply{18}{\xAgent}{\xOpen}{ack}
  \seqreply{19}{\xOpen}{\xNet}{DSTR\_SwitchDeled}
  \seqnote{20}{\xNet}{write CFG (DONE)}                  \seqstep{20}{(8)}
  \seqmsg{21}{\xNet}{\xPol}{DSTR\_GroupDeled1}
  \seqmsg{22}{\xNet}{\xOpen}{DSTR\_GroupDeled2}
  \seqreply{23}{\xOpen}{\xComm}{LeaveReply xN}           \seqstep{23}{(9)}
\end{tikzpicture}

\end{document}
```

</details>

<details>
<summary>展开图 5 的等宽原图</summary>

```text
CommLib               OpenINC               NetMgmt               Policy               IncAgent
   │                     │                     │                     │                     │
   │── Leave (first) ───►│                     │                     │                     │  .. (1)
   │                     │─ DSTR_GroupLeave ──►│                     │                     │
   │                     │                     │ write CFG (TEAR)    │                     │
   │──── Leave xN-1 ────►│                     │                     │                     │  .. (2)
   │                     │─DSTR_GroupLeave xN─►│                     │                     │
   │                     │                     │ write CFG (LEAVE)   │                     │
   │                     │                     │─── DSTR_GroupN ────►│                     │  .. (3)
   │                     │                     │                     │ read CFG            │
   │                     │                     │                     │ write CFG txn       │  .. (4)
   │                     │                     │◄── DSTR_GroupDel ───│                     │
   │                     │                     │ read TXN, build     │                     │  .. (5)
   │                     │◄─── DSTR_HostDel ───│                     │                     │  .. (6)
   │◄── HostConfig DEL ──│                     │                     │                     │
   │─────── Ack ────────►│                     │                     │                     │
   │                     │── DSTR_HostDeled ──►│                     │                     │
   │                     │◄── DSTR_SwitchDel ──│                     │                     │  .. (7)
   │                     │──────────────────────── del (reverse) ─────────────────────────►│
   │                     │◄───────────────────────────── ack ──────────────────────────────│
   │                     │─ DSTR_SwitchDeled ─►│                     │                     │
   │                     │                     │ write CFG (DONE)    │                     │  .. (8)
   │                     │                     │─ DSTR_GroupDeled1 ─►│                     │
   │                     │◄─ DSTR_GroupDeled2 ─│                     │                     │
   │◄── LeaveReply xN ───│                     │                     │                     │  .. (9)
   │                     │                     │                     │                     │
```

</details>

- **(1)** 任一成员的 Leave 即以 `DSTR_GroupLeave` 通知网络管理子系统，后者写入配置状态把组置 TEARING，停止受理该组的配置变更
- **(2)** 但必须收齐全部成员的 Leave 才真正回收（每个 Leave 写一次 GroupRequest(LEAVE)）；超时或成员失联时 IncManager **MAY** 单方面回收
- **(3)** 收齐后网络管理子系统以 `DSTR_GroupN` 请求回收，用户策略子系统读取配置状态取得该组全部对象
- **(4)** 用户策略子系统在一个事务内删除 IncTree 及其全部子对象、释放 SRAM 区间，以 `DSTR_GroupDel` 把 `txn_id` 交给网络管理子系统
- **(5)** 网络管理子系统读取变更集（含被删对象的提交前镜像）生成删除操作
- **(6)** 先拆主机侧：`DSTR_HostDel` 逐主机各发一条，CommLib 拆 QP、释放端侧窗口与结果缓冲，回执经 `DSTR_HostDeled` 回流
- **(7)** 再拆交换机侧，且顺序与安装相反：查询表 到 端点/管道 到 上下文 到 资源块；`DSTR_SwitchDel` 逐节点、逐类别各发一条，回执经 `DSTR_SwitchDeled` 回流
- **(8)** 全部确认后写入配置状态（GroupRequest(LEAVE)=DONE）并释放 GID，以 `DSTR_GroupDeled1` 通知用户策略子系统
- **(9)** 以 `DSTR_GroupDeled2` 让 OpenINC 子系统对每个 rank 的 Leave 各回一次

HostConfig DEL 指 `is_delete` 置位的 HostConfig 消息（[3.3.5 节](#335-主机配置)）；

各 `DSTR_*` 消息的含义与上下文见 [7.2.2 节](#722-消息类型目录)

[返回目录](#目录)

## 3 OpenINC 子系统

### 3.1 OpenINC 协议

#### 3.1.1 协议要配置的交换机抽象

OpenINC 面向 IncAgent 的部分本质上是在配置[《概况和数据平面》](01-data-plane.md)定义的三类抽象：

| 抽象 | 数据面出处 | 控制面动作 | 关键参数 |
| --- | --- | --- | --- |
| 查询表（LookupTable） | 数据面 [3.2](01-data-plane.md#32-交换机查询表) / [6.2](01-data-plane.md#62-状态与查询表) / [7.3](01-data-plane.md#73-状态与查询表) 节 | 增、删、改、查规则 | 匹配域（三元组与 BTH OpCode）、动作（模块启用开关加参数） |
| 上下文（Context） | 数据面 [6.2](01-data-plane.md#62-状态与查询表) / [7.3](01-data-plane.md#73-状态与查询表) 节 | 建组时创建，销毁时删除 | 模式、原语、数据类型、规约算子、`N`、`W`、扇入、根端点、资源块指针 |
| 资源块（Resource Block） | 数据面 [6.2](01-data-plane.md#62-状态与查询表) / [7.2](01-data-plane.md#72-管道pipe抽象) 节的 payload / degree / arrived 缓冲 | 分配区间、释放、经间接层重绑 | 整块区间的大小、对齐、块内按状态类型的划分 |

间接层：上下文经 `rb_id` 指针引用资源块。因此重分配 SRAM 只需改上下文的指针，不必重下发查询表规则 —— 这是资源模型的核心机制，也是[第 5 节](#5-用户策略子系统参考设计)三类策略都能低成本调整分配的前提。

#### 3.1.2 协议覆盖的六类交互

| 交互 | 方向 | 定义于 |
| --- | --- | --- |
| CommLib / IncAgent 与 IncManager 建连与保活 | 节点主动发起 | [3.3.1](#331-交换机--主机建连) |
| 交换机 / 主机能力上报 | 节点到 IncManager | [3.3.2](#332-交换机--主机能力上报) |
| 拓扑探索（LLDP 收发） | 双向 | [3.3.3](#333-拓扑探索) |
| 交换机规则下发 | IncManager 到 IncAgent | [3.3.4](#334-交换机规则下发) |
| 主机配置（RDMA 连接 QP 与初始序列号） | IncManager 到 CommLib | [3.3.5](#335-主机配置) |
| 节点配置读取 | IncManager 到节点 | [3.3.6](#336-节点配置读取) |

#### 3.1.3 信道

| 连接 | 端点 | 传输 | 端口 | 编码 |
| --- | --- | --- | --- | --- |
| IncAgent 连接 | IncManager ↔ IncAgent | TCP / TLS 1.3 | 6675 | RPC |
| CommLib 连接 | IncManager ↔ CommLib | TCP / TLS 1.3 | 6676 | RPC |

两类连接使用同一套 OpenINC 消息定义，仅可用消息子集不同；采用 RPC 接口通信。控制流量 **MUST** 与 RDMA 数据流量隔离：走独立信道或带内独立 TC 队列。

RPC 描述请求、响应与流式返回的语义。第 7 节的公共头与接口为实现参考，不构成可直接编译的 IDL 或完整的跨厂商序列化规范。对接双方须事先约定同一传输绑定，明确帧边界、头部承载位置、字节序、方法与消息类型映射、消息体编码、事务关联、流式结束与错误语义。绑定不一致时不得启动配置下发。不能仅凭版本一致推断字节流可互通。
### 3.2 子系统状态

**OpenINC 子系统不保存任何持久状态。它只维护**：

| 状态 | 内容 | 生命周期 |
| --- | --- | --- |
| IncAgent 连接表 | `node_id` → 连接句柄、协商版本、会话状态、最近心跳时间 | 随连接建立与断开 |
| CommLib 连接表 | `host_id` → 连接句柄、协商版本、会话状态、最近心跳时间 | 随连接建立与断开 |
| 在途 RPC 上下文 | xid → 待回复的上层请求（如各 rank 的 `CommunicatorJoin`） | 随请求完成 |

进程重启后这些全部丢失且无需恢复 —— 节点会重新连接，能力会重新上报，权威状态在状态事件子系统（[2.3 节](#23-incmanager-的状态)）；本子系统也不读写任何状态。

对内只暴露三个接口，不暴露任何连接对象，保证上层子系统不持有 socket、不感知重连：

```protobuf
service OpenIncService {
    rpc SendToNode   (NodeId, Message)  returns (Ack);          // 向指定节点发消息
    rpc QuerySession (NodeId)           returns (SessionInfo);  // 会话态查询
    rpc ListNodes    (NodeFilter)       returns (NodeId[]);     // 已连接节点枚举
}
```

其余一切经消息（[7.2 节](#72-消息发布与订阅)）。

### 3.3 子系统服务及工作流程

#### 3.3.1 交换机 / 主机建连

系统初始化（[2.4 节](#24-工作流程系统初始化)）中的子过程。

1. IncAgent 与 CommLib 主动连接 IncManager 的对应端口（节点侧持有控制器地址，控制器不主动外连）；
2. 节点发 `Hello`（自身支持版本列表、角色、`node_uuid`），IncManager 回 `HelloReply`（协商版本 = 最高公共版本；不兼容则 `accepted=false` 并关闭）；
3. OpenINC 子系统建立连接表项，通过 `INIT_NodeJoin` 类型消息通知网络管理子系统（上下文含 `role` 字段区分交换机与主机）（[4.2.1 节](#421-网络管理子系统订阅-openinc-子系统的消息)）；
4. 保活：运行时双方周期性交换 `EchoRequest` / `EchoReply`，缺省 `ECHO_INTERVAL` = 1 s；连续 `ECHO_FAIL_MULT`（缺省 3）个周期未收到应答即判定失联，通过 `EXPT_NodeDiscon` 类型消息通知网络管理子系统（[4.2.1 节](#421-网络管理子系统订阅-openinc-子系统的消息)），再由其通过 `EXPT_PhyChange` 类型消息通知用户策略子系统（[4.2.4 节](#424-网络管理子系统主动通知)）；
5. 重连时凭 `node_uuid` 核对身份，避免被当作新节点。

#### 3.3.2 交换机 / 主机能力上报

系统初始化（[2.4 节](#24-工作流程系统初始化)）中的子过程。

1. 网络管理子系统通过 `INIT_CapReq` 类型消息（上下文 `node_id`）通知 OpenINC 子系统；
2. OpenINC 子系统选取该节点的连接，发 `CapabilityRequest` 消息；
3. 节点回 `CapabilityReply`，内容按角色区分：

   | 角色 | 上报内容 |
   | --- | --- |
   | 交换机 | 支持模式位掩码、支持原语、支持数据类型与规约算子、是否支持可复现规约、SRAM 总量与最小粒度 / 对齐、最大在网计算载荷、最大组数 / 端点数 / 管道数、端口列表（`port_id`、MAC、IP、速率、oper 状态） |
   | 主机 | 网卡端口列表（MAC、IP、速率）、可用 QP 数量上限、支持的 MTU、支持模式 |

4. OpenINC 子系统通过 `INIT_CapReply` 类型消息把 `CapabilityReply` 交给网络管理子系统，后者据此写入物理状态（[4.2.1 节](#421-网络管理子系统订阅-openinc-子系统的消息)）。

节点能力发生变化时（如端口 up/down），节点主动发 `AsyncEvent(PORT_STATUS)`，OpenINC 子系统通过 `EXPT_PortStatus` 类型消息通知网络管理子系统，后者写入物理状态（[4.2.1 节](#421-网络管理子系统订阅-openinc-子系统的消息)），再通过 `EXPT_PhyChange` 类型消息通知用户策略子系统（[4.2.4 节](#424-网络管理子系统主动通知)）。

节点还会以同一条 `AsyncEvent` 通道上报数据面侧的异步事件（`CONTEXT_FAULT`、`GROUP_TIMEOUT`、`LINK_DEGRADED`、`RESOURCE_ALERT`，[7.1.3 节](#713-关键消息)）。这类事件不属于能力变化，OpenINC 子系统一律原样转成 `EXPT_NodeAsync` 类型消息通知网络管理子系统，不做任何解释；由网络管理子系统按 [4.2.1 节](#421-网络管理子系统订阅-openinc-子系统的消息)判定影响范围并决定是否通过 `EXPT_PhyChange` 通知用户策略子系统。

#### 3.3.3 拓扑探索

系统初始化（[2.4 节](#24-工作流程系统初始化)）中的子过程。

**采用 LLDP 注入式探索，由控制器驱动**：

1. 网络管理子系统通过 `INIT_LldpSend` 类型消息（上下文 `node_id`、`port_id`）通知 OpenINC 子系统；
2. OpenINC 子系统选取该节点连接，发 `EmitLldp(port_id)` 消息；
3. 节点从指定物理端口发出一个 LLDP 报文，报文 TLV 中携带本节点标识与本端口标识；
4. 对端节点的物理端口收到该 LLDP 报文后，经 OpenINC 协议上报 LldpReceived(本节点 `node_id`、本端口 `port_id`、报文中携带的对端 `node_id` 与 `port_id`)；
5. OpenINC 子系统通过 `INIT_LldpRecv` 类型消息通知网络管理子系统；
6. 网络管理子系统合成链路并写入物理状态：两个方向都收到才置 `Link.state = UP`；只有一个方向的置 `HALF`，**MUST NOT** 被策略子系统用作 IncTree 的边（[2.3.2 节](#232-物理状态数据结构)）；
7. 周期重探：每 `LLDP_INTERVAL`（缺省 5 s）重发一轮；连续 `LLDP_FAIL_MAX`（缺省 3）轮未刷新的链路置 `DOWN` 并触发受影响组的评估。

#### 3.3.4 交换机规则下发

通信组创建时的子过程见 [2.5 节](#25-工作流程运行时通信组创建)（时序见[图 4](#图-4-通信组创建create-分配-gid各-rank-join双侧配置)），销毁时的子过程见 [2.6 节](#26-工作流程运行时通信组销毁)（时序见[图 5](#图-5-通信组销毁首个触发收齐回收先主机后交换机)）。

1. 用户策略子系统计算放置与资源分配后，把结果作为一个事务写入配置状态（[2.3.5 节](#235-状态读写接口)），并通过 `CRT_GroupCfg` 类型消息（含 `txn_id`）通知网络管理子系统；
2. 网络管理子系统读取该事务的变更集，把其中的交换机规则部分按 `node_id` 分组，每组再按下表四个类别拆开，逐节点、逐类别各发布一条 `CRT_SwitchCfg` 类型消息，以上下文中的 `category` 字段区分类别（[4.2.3 节](#423-网络管理子系统订阅用户策略子系统的消息)）；OpenINC 子系统订阅 `CRT_SwitchCfg` 并取出对应内容下发；

   | 类别 | 发布的消息（category 取值） | 承载的消息 | 建议顺序约束 |
   | --- | --- | --- | --- |
   | 资源块分配 | `CRT_SwitchCfg(RB)` | `RbAlloc` / `RbFree` | 安装时最先，删除时最后 |
   | 上下文配置 | `CRT_SwitchCfg(CTX)` | `ContextMod(ADD/MODIFY/DELETE)` | 依赖资源块已分配 |
   | 端点与管道 | `CRT_SwitchCfg(EP)` | `EndpointConfig`、`PipeConfig`（仅 Mode-III） | 依赖上下文已建 |
   | 查询表配置 | `CRT_SwitchCfg(TBL)` | `TableEntryMod` | 安装时最后，删除时最先 |

   删除时改用 `DSTR_SwitchDel`，`category` 取值相同、发布次序相反。`CRT_SwitchCfg` / `DSTR_SwitchDel` 的通道名与上下文见 [7.2.2 节](#722-消息类型目录)；主机配置另用 `CRT_HostCfg` / `DSTR_HostDel`（[3.3.5 节](#335-主机配置)）。之所以按类别逐次发布而不发一个整包，是为了让顺序约束体现在消息的发布次序上：OpenINC 子系统不必解析载荷内容，按收到的先后逐个下发即可。

3. 每条消息的写入 **MUST** 在节点侧原子生效；节点逐条回执，OpenINC 子系统得到回执后通过 `CRT_SwitchCfged`（删除时 `DSTR_SwitchDeled`）类型消息把结果交给网络管理子系统；
4. 组级 all-or-nothing 由网络管理子系统编排：任一节点失败则对已成功节点按上表逆序下发删除操作回滚，并写入配置状态把 `GroupRequest` 置 `FAILED`（[2.3.3 节](#233-配置状态数据结构)），随后通过 `CRT_GroupBuilt1` 类型消息通知用户策略子系统（[4.2.4 节](#424-网络管理子系统主动通知)）。

#### 3.3.5 主机配置

通信组创建时的子过程见 [2.5 节](#25-工作流程运行时通信组创建)（时序见[图 4](#图-4-通信组创建create-分配-gid各-rank-join双侧配置)），销毁时的子过程见 [2.6 节](#26-工作流程运行时通信组销毁)（时序见[图 5](#图-5-通信组销毁首个触发收齐回收先主机后交换机)）。两种情形下主机侧 CommLib 都要相应建立或拆除该组的端侧状态：

1. 用户策略子系统计算放置与资源分配后，把结果作为一个事务写入配置状态（[2.3.5 节](#235-状态读写接口)），并通过 `CRT_GroupCfg` 类型消息通知网络管理子系统；
2. 网络管理子系统读取该事务的变更集，把其中的主机配置部分按 `host_id` 分组，逐主机发布一条 `CRT_HostCfg` 类型消息（`category = HOST`），OpenINC 子系统订阅并取出配置；
3. OpenINC 子系统根据 `host_id` 选取对应 CommLib 连接下发 `HostConfig` 消息；
4. 下发内容：

   | 字段 | 来源 | 用途 |
   | --- | --- | --- |
   | 首跳交换机端点 `<IP, QP>` | 放置结果 | CommLib 建 RoCE 连接的对端 |
   | 本 rank 端点的 QP 与初始 PSN | QP：CommLib 本地创建并经 CommunicatorJoin 上报；初始 PSN：IncManager 统一配置 | Mode-II 和 Mode-III **MUST** 全组相同初始 PSN（[数据面 4.2 节](01-data-plane.md#42-通信组初始化与销毁)） |
   | 消息窗口 `W`、报文槽数 `N` | 依据约定的每消息最大报文数 `M`、路径与可用缓冲计算 | 端侧滑动窗口流控（数据面 [图 5](01-data-plane.md#图-5-commlib-滑动窗口流控allreduce)） |
   | 模式 / 原语 / 数据类型 / 规约算子 | 建组参数 | 端侧原语行为 |
   | MTU、是否可复现 | 能力交集 | 端侧分片与缓冲 |

5. CommLib 使用入组前已创建并上报的本地 QP，按 HostConfig 完成对端、初始 PSN 等连接参数配置，并建立端侧窗口与结果缓冲后回 `HostConfigAck`；**MUST NOT** 因 HostConfig 重新创建或更换已上报的 QP。
6. OpenINC 子系统收到 `HostConfigAck` 后通过 `CRT_HostCfged` 类型消息通知网络管理子系统，后者写入配置状态回填 `HostRule`（[4.2.1 节](#421-网络管理子系统订阅-openinc-子系统的消息)）。

**通信组销毁时**：

1. OpenINC 子系统收到 CommLib 的 `CommunicatorLeave`，通过 `DSTR_GroupLeave` 类型消息通知网络管理子系统；
2. 收齐全部成员的 Leave 后，网络管理子系统通过 `DSTR_GroupN` 类型消息请求回收，用户策略子系统在一个事务内删除该组的全部配置状态对象并通过 `DSTR_GroupDel` 类型消息交回 `txn_id`（[2.3.5 节](#235-状态读写接口)）；网络管理子系统读取变更集生成删除操作，先逐主机发布 `DSTR_HostDel`（`HostConfig` 的 `is_delete` 置位），再按 [3.3.4 节](#334-交换机规则下发)四类的逆序逐节点发布 `DSTR_SwitchDel(TBL)` → `DSTR_SwitchDel(EP)` → `DSTR_SwitchDel(CTX)` → `DSTR_SwitchDel(RB)`；
3. 主机端 CommLib 拆 QP 并释放端侧状态；交换机 IncAgent 删除本机 INC 配置。

先主机后交换机的理由见 [2.6 节](#26-工作流程运行时通信组销毁)第 4 条：反序会导致端侧继续发包而交换机已无对应上下文。

#### 3.3.6 节点配置读取

用于一致性检查（[第 6 节](#6-系统稳健性)）与故障恢复。

1. 网络管理子系统通过 `AUDIT_Request` 类型消息（上下文 `node_id`、对象类型过滤）通知 OpenINC 子系统；
2. OpenINC 子系统下发 `ReadState` 消息，节点回 `ReadStateReply`（可分片，`MORE` 标志置位表示后续还有）；
3. 读取内容：

   | 节点类型 | 可读对象 |
   | --- | --- |
   | 交换机 | 查询表规则及计数器、上下文、资源块分配区间、端点 |
   | 主机 | 通信组端侧状态（GID、窗口参数、序列号进度）、RDMA 连接状态（QP 号、QP 状态机、对端） |

4. OpenINC 子系统通过 `AUDIT_Reply` 类型消息把读到的对象交给网络管理子系统，后者读取物理状态与配置状态逐项比对（[6.1 节](#61-配置与状态一致性检查)）。

[返回目录](#目录)

## 4 网络管理子系统

网络管理子系统是 IncManager 的业务中枢：合成拓扑、受理请求、生成规则、编排下发，并充当 OpenINC 子系统与用户策略子系统之间唯一的中介。它不保存持久状态 —— 一切状态经状态事件子系统读写（[2.3 节](#23-incmanager-的状态)）。

### 4.1 子系统状态

本子系统不保存任何持久状态，内存中只有编排所需的瞬时索引：

| 状态 | 内容 | 生命周期 |
| --- | --- | --- |
| 在途请求索引 | `req_id` → 尚未回流的 `CRT_SwitchCfged` / `CRT_HostCfged` / `DSTR_HostDeled` / `DSTR_SwitchDeled` 集合、超时计时器 | 随请求从 `PENDING` 到 `DONE` / `FAILED` |
| 拓扑探索计时器 | 每端口的 LLDP 重发与老化计时（[3.3.3 节](#333-拓扑探索)） | 随端口存在 |
| 巡检计时器 | `CONFIG_AUDIT_INTERVAL` 周期（[6.1 节](#61-配置与状态一致性检查)） | 常驻 |

进程重启后这些全部丢失且可重建：读取配置状态中 `state ∈ {PENDING, RESOLVED}` 的 `GroupRequest` 即可恢复在途请求的编排（已回流的结果已回填在配置状态的 oper 字段里，未回流的按超时处理）；计时器按[第 9 节](#9-参数与默认值)缺省值重启。权威状态在状态事件子系统（[2.3 节](#23-incmanager-的状态)）。

### 4.2 子系统服务及工作流程

#### 4.2.1 网络管理子系统订阅 OpenINC 子系统的消息

| 订阅的消息 | 处理动作 |
| --- | --- |
| `INIT_NodeJoin` 节点已建连 | 写入物理状态：建立或更新 `PhysicalNode.oper_state`（上下文 `role` 区分交换机与主机）；随即通过 `INIT_CapReq` 通知 OpenINC 子系统 |
| `INIT_CapReply` 能力已上报 | 在一个事务内写入物理状态：`PhysicalNode` 与 `NodePort`；随后对每个端口通过 `INIT_LldpSend` 通知 OpenINC 子系统发出 LLDP |
| `INIT_LldpRecv` 收到 LLDP | 写入物理状态：记录单向可达关系；两向齐备则合成 `Link(UP)`，否则 `HALF`。初始化阶段收敛后通过 `INIT_TopoChanged` 通知用户策略子系统；运行期新增链路通过 `EXPT_PhyChange` 通知 |
| `CRT_GidReq` 建组请求 | 分配 GID，写入配置状态：`IncTree(CREATED)` 与 `GroupRequest(CREATE, RESOLVED)`；通过 `CRT_GidReply` 通知 OpenINC 子系统回复 |
| `CRT_GroupJoin` 入组请求 | 写入配置状态：`GroupRequest(JOIN)`，`joined_count += 1`；收齐全部成员则置 `PENDING`，通过 `CRT_GroupJoinN` 通知用户策略子系统（[图 4](#图-4-通信组创建create-分配-gid各-rank-join双侧配置)） |
| `CRT_SwitchCfged` 交换机配置结果 | 写入配置状态：回填 oper 字段并推进 `GroupRequest` 状态机；失败则触发逆序回滚（[3.3.4 节](#334-交换机规则下发)第 4 条） |
| `CRT_HostCfged` 主机配置结果 | 写入配置状态：回填 `HostRule`；与 `CRT_SwitchCfged` 一起构成"组就绪"判据。全部就绪则写 `GroupRequest = DONE`、`IncTree = ACTIVE`，通过 `CRT_GroupBuilt1` 通知用户策略子系统、通过 `CRT_GroupBuilt2` 通知 OpenINC 子系统回复各 rank |
| `DSTR_GroupLeave` 离组请求 | 首个：写入配置状态 `IncTree.state = TEARING`；每个：写 `GroupRequest(LEAVE)`；收齐全部成员后置 `PENDING`，通过 `DSTR_GroupN` 通知用户策略子系统（[图 5](#图-5-通信组销毁首个触发收齐回收先主机后交换机)） |
| `DSTR_HostDeled` / `DSTR_SwitchDeled` 删除结果 | 同 `CRT_HostCfged` / `CRT_SwitchCfged`；全部确认后写 `GroupRequest(LEAVE) = DONE`、释放 GID，通过 `DSTR_GroupDeled1` 通知用户策略子系统、通过 `DSTR_GroupDeled2` 通知 OpenINC 子系统回复各 rank |
| `EXPT_NodeDiscon` 节点失联 | 写入物理状态：该节点 `oper_state = DOWN`、其上 `Link` 置 `DOWN`；提交后通过 `EXPT_PhyChange` 通知用户策略子系统（[6.2 节](#62-故障检测和转移)） |
| `EXPT_PortStatus` 端口状态变化 | 写入物理状态：`NodePort.oper_state`；端口 down 则相关 `Link` 置 `DOWN`；提交后通过 `EXPT_PhyChange` 通知用户策略子系统 |
| `EXPT_NodeAsync` 数据面异步事件 | 节点上报的 `CONTEXT_FAULT`、`GROUP_TIMEOUT`、`LINK_DEGRADED`、`RESOURCE_ALERT`（[7.1.3 节](#713-关键消息)）；在事务内写入相关对象的 oper 字段，提交后按 [4.2.4 节](#424-网络管理子系统主动通知)判定影响范围、决定是否通过 `EXPT_PhyChange` 通知用户策略子系统 |
| `AUDIT_Reply` 节点配置读取结果 | 交给一致性检查流程（[6.1 节](#61-配置与状态一致性检查)） |

所有写入 **MUST** 在事务中进行，提交后才发布消息（[2.2 节](#22-incmanager-的子系统)约束 2）。

#### 4.2.2 网络管理子系统读写状态

本子系统对状态事件子系统的全部读写如下（接口见 [2.3.5 节](#235-状态读写接口)）：

| 操作 | 对象 | 时机 |
| --- | --- | --- |
| 写入物理状态 | `PhysicalNode`、`NodePort`、`Link` | `INIT_NodeJoin` / `INIT_CapReply` / `INIT_LldpRecv`、`EXPT_NodeDiscon` / `EXPT_PortStatus`；一致性巡检发现物理偏差（[6.1 节](#61-配置与状态一致性检查)） |
| 写入配置状态 | `GroupRequest` 全生命周期；`IncTree.state`；`Endpoint` / `HostRule` 的 oper 回填字段 | `CRT_GidReq` / `CRT_GroupJoin` / `CRT_SwitchCfged` / `CRT_HostCfged`、`DSTR_GroupLeave` / `DSTR_HostDeled` / `DSTR_SwitchDeled` |
| 读取事务变更集 | `ReadTxn(txn_id)` | 收到 `CRT_GroupCfg` / `DSTR_GroupDel` 后（[4.2.3 节](#423-网络管理子系统订阅用户策略子系统的消息)） |
| 读取配置状态 | 某组的 `IncTree` 及子对象；`GroupRequest` | 回滚时取该组已安装对象；重启恢复（[4.1 节](#41-子系统状态)） |
| 读取物理状态 | 全部 | 合成链路时核对 `NodePort`；重启恢复 |

本子系统 **MUST NOT** 修改用户策略子系统写入的放置结果本身（`TreeNode`、`Endpoint` 的放置字段、`TreeEdge`、`LookupRule`、`SramRange` 的分配字段）；发现不可执行时只把 `GroupRequest` 置 `FAILED`，通过 `CRT_GroupBuilt1` 交还用户策略子系统决定。

#### 4.2.3 网络管理子系统订阅用户策略子系统的消息

用户策略子系统只发两种消息：`CRT_GroupCfg`（一次放置的事务已提交）与 `DSTR_GroupDel`（一次回收的事务已提交），上下文都含 `req_id`、`gid`、`txn_id`。本子系统的处理相同：

1. 读取事务变更集 `ReadTxn(txn_id)`，得到本次新建（或删除，含提交前镜像）的全部配置对象；
2. 把变更集里的交换机部分按 `node_id` 分组，再按 [3.3.4 节](#334-交换机规则下发)的四个类别（`RB`、`CTX`、`EP`、`TBL`）拆开；主机部分按 `host_id` 分组为 `HOST` 类别，共五个类别；
3. 逐节点 / 逐主机、逐类别各发布一条消息：安装时为 `CRT_SwitchCfg`（`category ∈ RB/CTX/EP/TBL`）与 `CRT_HostCfg`（`HOST`）；删除时为 `DSTR_HostDel`（`HOST`，先发）与 `DSTR_SwitchDel`（`TBL → EP → CTX → RB` 逆序，后发）。OpenINC 子系统按收到的先后逐条下发 —— [3.3.4](#334-交换机规则下发) 与 [3.3.5 节](#335-主机配置)的顺序约束即由发布次序表达 —— 并把每条的执行结果以 `CRT_SwitchCfged` / `CRT_HostCfged` / `DSTR_HostDeled` / `DSTR_SwitchDeled` 回流；
4. 逐条核对回流结果、推进 `GroupRequest` 状态机（[4.2.1 节](#421-网络管理子系统订阅-openinc-子系统的消息)）。

#### 4.2.4 网络管理子系统主动通知

本子系统是唯一的中介，向上（用户策略子系统）与向下（OpenINC 子系统）主动发布的消息如下：

**消息订阅与触发条件**

| 消息 | 订阅者 | 触发 |
| --- | --- | --- |
| `INIT_TopoChanged` 物理状态已收敛 | 用户策略子系统 | 初始化阶段链路探索收敛 |
| `EXPT_PhyChange` 物理状态变化 | 用户策略子系统 | 运行期物理状态提交变更 |
| `CRT_GroupJoinN` 请求放置 | 用户策略子系统 | 收齐全部 `N` 个 Join，`GroupRequest` 转 `PENDING` |
| `DSTR_GroupN` 请求回收 | 用户策略子系统 | 收齐全部成员的 Leave，`GroupRequest(LEAVE)` 转 `PENDING` |
| `CRT_GroupBuilt1` / `DSTR_GroupDeled1` 请求完成 | 用户策略子系统 | `GroupRequest` 到达 `DONE` 或 `FAILED` |
| `AUDIT_Alert` 一致性告警 | 用户策略子系统 | 一致性检查发现配置偏差 |
| `INIT_CapReq` / `INIT_LldpSend` | OpenINC 子系统 | 节点建连后 / 能力上报后 |
| `CRT_GidReply` / `CRT_GroupBuilt2` / `DSTR_GroupDeled2` | OpenINC 子系统 | 请求受理 / 完成 |
| `CRT_SwitchCfg` / `CRT_HostCfg` / `DSTR_HostDel` / `DSTR_SwitchDel` | OpenINC 子系统 | 读取变更集之后，逐节点 / 逐主机、逐类别发布 |
| `AUDIT_Request` 读取节点配置 | OpenINC 子系统 | 巡检周期到 |

**消息上下文与处理**

| 消息 | 上下文 | 订阅者的典型反应 |
| --- | --- | --- |
| `INIT_TopoChanged` 物理状态已收敛 | 节点数、链路数 | 读取物理状态；开始受理 `CRT_GroupJoinN` |
| `EXPT_PhyChange` 物理状态变化 | 变更的节点 / 端口 / 链路及变更类型 | 链路 down 时读取 `LinkLoadView` 找受影响组，决策重建或降级（[6.2 节](#62-故障检测和转移)） |
| `CRT_GroupJoinN` 请求放置 | `req_id`、gid、建组参数、全体成员的 `<rank, node_id, 端点>` | 读状态、算放置与分配、写配置状态、发 `CRT_GroupCfg`（[图 4](#图-4-通信组创建create-分配-gid各-rank-join双侧配置)） |
| `DSTR_GroupN` 请求回收 | `req_id`、gid、退出的 rank 列表、是否整组销毁 | 读配置状态、在一个事务内删除、发 `DSTR_GroupDel`（[图 5](#图-5-通信组销毁首个触发收齐回收先主机后交换机)） |
| `CRT_GroupBuilt1` / `DSTR_GroupDeled1` 请求完成 | `req_id`、gid、新状态、`reason_code` | 记录结果；`FAILED` 时决定是否换策略重试 |
| `AUDIT_Alert` 一致性告警 | 告警类型、gid、`node_id`、期望值与实际值 | 修复（重建该组）或通知管理员（[6.1 节](#61-配置与状态一致性检查)第 4 步） |
| `INIT_CapReq` / `INIT_LldpSend` | `node_id`（`INIT_LldpSend` 另含 `port_id`） | 向节点发 `CapabilityRequest` / `EmitLldp`（[3.3.2](#332-交换机--主机能力上报)、[3.3.3](#333-拓扑探索) 节） |
| `CRT_GidReply` / `CRT_GroupBuilt2` / `DSTR_GroupDeled2` | `rpc_ctx`、结果（GID / 成功 / 失败原因） | 回复 CommLib 的 RPC |
| `CRT_SwitchCfg` / `CRT_HostCfg` / `DSTR_HostDel` / `DSTR_SwitchDel` | gid、`category`（`RB` / `CTX` / `EP` / `TBL` / `HOST`）、`node_id` 或 `host_id`、`RuleBatch` 或 `HostConfig`、`is_delete` | 按收到次序逐条下发（[3.3.4](#334-交换机规则下发)、[3.3.5](#335-主机配置) 节） |
| `AUDIT_Request` 读取节点配置 | `node_id`、对象类型过滤 | 向节点发 `ReadState`（[3.3.6 节](#336-节点配置读取)） |

两类消息的用途必须区分。发送给用户策略子系统的消息通知状态变化并请求重新计算，发送给 OpenINC 子系统的消息指示下发配置。两类消息均在事务提交后发出，订阅者读取已提交的状态。

本版本中，消息总线不保证跨订阅者的投递顺序。系统的定序点是状态事件子系统的事务提交（[2.3.5 节](#235-状态读写接口)第 4 条），当前设计不依赖跨订阅者顺序。

[返回目录](#目录)

## 5 用户策略子系统（参考设计）

策略子系统可插拔。IncManager **MUST** 内置以下三类策略，并 **SHOULD** 暴露统一钩子供外部策略实现：

```text
interface PlacementPolicy {
    rpc Eligible          (JoinParams, PhysicalSnapshot, ViewSnapshot) returns (bool, Reason);
    rpc BuildTree         (JoinParams, PhysicalSnapshot, ViewSnapshot) returns (IncTreeSpec[]);
    rpc AllocateResources (IncTreeSpec, ViewSnapshot)                  returns (Allocation);
    rpc OnRelease         (gid)                                        returns (Actions);
}
```

三类策略共用同一骨架：读状态 → 跑算法 → 写配置 → 发 `CRT_GroupCfg`。策略以 `policy_id` 在建组时指定，缺省由 IncManager 配置。

策略的触发流程。策略子系统不主动轮询，由以下六类信号驱动：

| 触发源 | 消息 | 典型动作 |
| --- | --- | --- |
| 新的建组请求 | `CRT_GroupJoinN`（[4.2.4 节](#424-网络管理子系统主动通知)、[图 4](#图-4-通信组创建create-分配-gid各-rank-join双侧配置)） | 为该组做放置与资源分配 |
| 新的销毁请求 | `DSTR_GroupN`（[4.2.4 节](#424-网络管理子系统主动通知)、[图 5](#图-5-通信组销毁首个触发收齐回收先主机后交换机)） | 计算回收方案，删除该组的全部配置状态对象 |
| 下发结果回流 | `CRT_GroupBuilt1` / `DSTR_GroupDeled1`（[4.2.4 节](#424-网络管理子系统主动通知)） | `DONE` 记账收尾；`FAILED` 决定是否换策略重试 |
| 拓扑或资源变化 | `INIT_TopoChanged` / `EXPT_PhyChange`（[4.2.4 节](#424-网络管理子系统主动通知)） | 查 `LinkLoadView` 找出受影响的活跃组，决定重建、迁移或降级 |
| 一致性告警 | `AUDIT_Alert`（[6.1 节](#61-配置与状态一致性检查)） | 修复（重建该组）或通知管理员 |
| 周期性重算 | 本地定时器（`POLICY_RECOMPUTE_INTERVAL`，缺省 300 s） | 全局扫描碎片与负载倾斜，必要时对空闲组做整理 |

其中 `EXPT_PhyChange` 是可选订阅 —— 只关心新建组的简单策略可以不订阅它；需要对故障做反应的策略（如 EDT 在链路 down 后另择树）**SHOULD** 订阅。周期性重算 **MAY** 由实现方关闭。

策略的下发流程。策略子系统不直接与 OpenINC 子系统通信，也不自己下发任何规则。它把算好的结果写入配置状态、再发一条消息即告完成：

1. 策略子系统在一个事务内写入本次放置的全部结果（[2.3.5 节](#235-状态读写接口)约束 2），得到 `txn_id`；
2. 策略子系统通过 `CRT_GroupCfg` 类型消息（回收时 `DSTR_GroupDel`）把 `req_id`、`gid`、`txn_id` 交给网络管理子系统 —— 这是策略子系统发出的仅有的两种消息；
3. 网络管理子系统读取变更集，按 [4.2.3 节](#423-网络管理子系统订阅用户策略子系统的消息)把结果分成五个类别，逐节点 / 逐主机、逐类别发布 `CRT_SwitchCfg` / `CRT_HostCfg`（回收时 `DSTR_HostDel` / `DSTR_SwitchDel`）；
4. OpenINC 子系统按收到次序执行下发（[3.3.4](#334-交换机规则下发)、[3.3.5](#335-主机配置) 节），执行结果回流；
5. 网络管理子系统核对结果，推进 `GroupRequest` 状态机，并以 `CRT_GroupBuilt1`（回收时 `DSTR_GroupDeled1`）把 `DONE` / `FAILED` 通知回策略子系统；失败则先按 [3.3.4 节](#334-交换机规则下发)逆序回滚。

这条链路保证了策略只表达意图、不承担下发，也使得任何一次下发失败都能收敛到统一的回滚路径。

### 5.1 策略一：边不重叠树（Edge-Disjoint Tree）

适用：固定功能硬件。这类交换机复用静态入口缓冲、无法虚拟化，一个物理端口通常只能服务一个通信组，因此多棵聚合树不得共享任何一条边。

读取状态：`ReadPhysical`（节点与链路）、`ReadView(LinkLoadView)`（哪些边已被占用）。

**算法（Clos 候选根）**：

1. 从拓扑中移除所有已被活跃 EDT 占用的边；
2. 自低层向高层逐层扫描交换机；
3. 找到最低的那一层，使该层存在交换机能在不经过更高层的前提下到达全部组成员；
4. 返回这些交换机作为候选根；无候选则 `Eligible` 失败，`Request=FAILED(NO_EDT)`。

EDT 把树的放置与资源分配解耦：先定树，再在每个树节点上独立分配 SRAM。

写入配置：`IncTree` + 各 `TreeNode` + `Endpoint` + `TreeEdge` + 每节点整块 `SramRange` + `LookupRule`。因为边独占，同一入端点上的报文必定属于同一个组，`match_tuple` 无需区分并发组 —— 匹配可以退化到“入端点加 `match_opcode`”这一粗粒度。

### 5.2 策略二：空间复用（Spatial Multiplexing）

适用：多租户并发。把单层静态划分推广到集群级多层拓扑，让多个互不干扰的组同时存在。

读取状态：`ReadPhysical`、`ReadView(NodeSramView)`（各节点空闲区间与最大空洞）、`ReadView(LinkLoadView)`（`path_width`）。

算法（联合优化）：不再把放置与分配分开，而是以 path width 作为联合度量 —— 同时考虑可用带宽与可用 SRAM 容量。Clos 上用贪心迭代自低层向高层扫描，输出候选 IncTree 的 Pareto 前沿：

- 一端是浅树：跳数少、时延低，适合同步类原语（Barrier、小消息 AllReduce）；
- 另一端是深树：跳数多但沿路聚合缓冲总量大、吞吐高，适合大消息训练流量；
- 注意：本策略可能故意选择更长的路径 —— 若其更大的聚合缓冲能换来更高的总吞吐。

由管理员策略或建组请求里的 `message_size_hint` 在前沿上选点。

写入配置：与 EDT 的关键差别是匹配域必须足够精确以区分并发组 —— `match_tuple` **MUST** 用满 (SIP, DIP, Dest-QP) 三元组，再加 `match_opcode`（[2.3.3 节](#233-配置状态数据结构)）。同一物理节点上多组规则并存，靠 `match_tuple` 的精确匹配在数据面区分，靠 `gid + node_id + rule_id` 联合主键（[2.3.3 节](#233-配置状态数据结构)）在控制面回收；`SramRange` 之间互不重叠。

### 5.3 策略三：时间复用（Temporal Multiplexing）

适用：高利用率、允许超订的场景。让多个组分时共享同一块物理 SRAM。

读取状态：同 [5.2 节](#52-策略二空间复用spatial-multiplexing)，外加各组的占空比（duty cycle）历史（由 `NodeSramView.oversubscribed_bytes` 与组的调用统计得出）。

容量模型：节点可用容量 = 未分配空间 + 按占空比加权的超订块。一块 SRAM 若被某组占用但该组只在 30% 的时间里真正通信，其 70% 可计入其他组的可用容量。

算法：在加权容量模型下做联合放置与分配 —— 拥塞环境下仍可能找到可行解。互斥保障有两条路径：

- 首选：调度错峰。由上层作业调度器保证共享同一资源的组不并发调用。3D 并行训练是天然场景 —— 张量并行（TP）与数据并行（DP）组的通信相位本就交替，可无竞争地共享同一硬件；
- 竞争回退（去中心或无法调度时）。组在交换机驻留的记录器上以 FCFS 抢锁；若未能锁定整棵树的全部资源，则执行 all-or-nothing 释放并回退到主机侧通信（如 NCCL），防止半占用、保证全系统推进。

写入配置：在 [5.2 节](#52-策略二空间复用spatial-multiplexing)基础上额外写入 —— `SramRange.oversubscribed = true`（允许区间重叠，但受 [2.3.3 节](#233-配置状态数据结构)约束 3 限制在同租户内）；记录器对象（承载 FCFS 锁），建组时安装、销毁时回收。`OnRelease` **MUST** 精确回收本组区间，不得误删共享区间上其他组的记录。

### 5.4 三类策略对比

| 比较项 | 边不重叠树 | 空间复用 | 时间复用 |
| --- | --- | --- | --- |
| 边可否共享 | 否 | 是 | 是 |
| SRAM 区间可否重叠 | 否 | 否 | 是（超订，限同租户） |
| 放置与分配 | 解耦（先树后资源） | 联合优化（path width） | 联合优化（加权容量） |
| 输出 | 候选根集合 | Pareto 前沿 | 可行解加互斥方案 |
| 匹配域精度 | 粗（入端点加 OpCode） | 精确（三元组加 OpCode） | 精确加记录器 |
| 失败处理 | `NO_EDT` | `RESOURCE_EXHAUSTED` | 回退主机通信 |
| 适用硬件 | 固定功能 | 可虚拟化 | 可虚拟化且可调度 |

[返回目录](#目录)

## 6 系统稳健性

本节合并配置一致性检查与容错机制 —— 两者都在回答同一个问题：当设备实际状态与控制器意图发生偏离时，系统如何发现并收敛。

### 6.1 配置与状态一致性检查

正常路径是单向的：用户策略子系统写配置状态并发 `CRT_GroupCfg` → 网络管理子系统读取变更集、发 `CRT_SwitchCfg` / `CRT_HostCfg` → OpenINC 子系统向设备安装规则。这条路径只保证“意图被下发过”，不保证“设备现在仍与意图一致”—— 设备可能被带外修改、掉电重启、或下发时部分失败而未被察觉。

**因此增加一条反向核对闭环**：

1. 网络管理子系统周期性（`CONFIG_AUDIT_INTERVAL`，缺省 60 s）通过 `AUDIT_Request` 类型消息让 OpenINC 子系统读取各节点的实际配置（[3.3.6 节](#336-节点配置读取)）；
2. OpenINC 子系统把读到的结果通过 `AUDIT_Reply` 类型消息交给网络管理子系统；
3. 网络管理子系统读取物理状态与配置状态，与之逐项比对；
4. 发现不一致时，网络管理子系统通过 `AUDIT_Alert` 类型消息通知用户策略子系统，后者决定修复（如重建该组）或通知管理员。

**比对与处置分两条支路**：

| 不一致的类别 | 判定依据 | 处置 |
| --- | --- | --- |
| 物理状态不一致 | 节点上报的端口、速率、SRAM 总量等与 `PhysicalNode` / `NodePort` 不符 | 写入物理状态（视图状态由状态事件子系统随之派生）；随后通过 `EXPT_PhyChange` 通知用户策略子系统 |
| 配置状态不一致 | 设备上的查询表规则、上下文、资源块区间、主机端侧状态与 `LookupRule` / `SramRange` / `HostRule` 不符 | 不自动修改配置状态，直接通过 `AUDIT_Alert` 通知用户策略子系统，并上报网络管理员 |

两者处置不同的理由：物理状态的真值在设备侧（设备实际有多少端口、多大 SRAM，控制器只是观测者），发现偏差就该以设备为准更新；配置状态的真值在控制器侧（那是控制器下发的意图），设备与之不符说明中间出了问题，此时以任何一方为准都可能是错的。

**具体告警类型**：

| 告警 | 含义 |
| --- | --- |
| `CONFIG_MISSING` | 设备上缺少配置状态中存在的对象 |
| `CONFIG_ORPHAN` | 设备上多出配置状态中不存在的对象 |
| `CONFIG_MISMATCH` | 同一对象字段值不一致（附期望值与实际值） |

网络管理子系统只告警，不自动修复。之所以不自动重下发：其一，不一致的成因未知（带外修改、硬件故障、控制器自身缺陷），盲目覆盖会掩盖真实问题；其二，巡检可能与正在进行的建组或销毁事务交叠，自动修复有与在途变更相互踩踏的风险。修复与否由用户策略子系统决定：可对受影响组走重建路径（[6.2 节](#62-故障检测和转移)），或上报管理员、经确认后触发组重初始化。

与重连校验的区别：重连校验是事件驱动的一次性核对（节点重连时由节点主动上报摘要）；本节是正常运行期间由控制器主动发起的周期性巡检，两者互补。

### 6.2 故障检测和转移

保活机制见 [3.3.1 节](#331-交换机--主机建连)。节点会话状态机：`INIT → ACTIVE ⇄ PROBING → RECONNECT → ACTIVE`，任一状态遇本地故障或优雅关闭转 `SHUTDOWN`。`PROBING` 期间保留已装表项，拒绝新指令。

节点与 IncManager 失联时进入失联保持（fail-secure）：

- 已安装的规则与资源块 **MUST NOT** 被擦除，数据面继续运行；
- 仅带老化时间的表项按期老化，并缓存移除事件，重连后补发；
- ETH+ 不支持失联自治（fail-standalone）—— 节点无自主决策权，不得在失联期间自行改变已装配置。

控制器失联期间不能建立新组。仅当已安装规则保持有效且数据路径正常时，已建组才可继续运行。

**失联事件在子系统间的流转**：

| 步骤 | 子系统 | 动作 |
| --- | --- | --- |
| 1 | OpenINC | 检测到 Echo 超时或连接断开，通过 `EXPT_NodeDiscon` 通知网络管理子系统（[3.3.1 节](#331-交换机--主机建连)） |
| 2 | 网络管理 | 写入物理状态：在事务内把该 `PhysicalNode.oper_state` 置 `DOWN`，相关 `Link` 置 `DOWN` |
| 3 | 网络管理 | 提交后通过 `EXPT_PhyChange` 通知用户策略子系统（[4.2.4 节](#424-网络管理子系统主动通知)） |
| 4 | 用户策略 | 收到通知，读取视图状态 `LinkLoadView` 找出受影响的 `IncTree` 集合 |
| 5 | 用户策略 | 对每个受影响组决策：重建（另择路径，在一个事务内写新配置状态，发 `CRT_GroupCfg`）或降级（在一个事务内删除该组配置状态，发 `DSTR_GroupDel`；CommLib 收到 `HostConfig` 删除即回退主机通信） |
| 6 | 网络管理 | 读取变更集，生成规则差分并逐节点 / 逐类别发布 `CRT_SwitchCfg` / `CRT_HostCfg`（重建）或 `DSTR_HostDel` / `DSTR_SwitchDel`（降级） |
| 7 | OpenINC | 按收到次序向节点安装或删除规则，结果经 `CRT_SwitchCfged` / `CRT_HostCfged` / `DSTR_HostDeled` / `DSTR_SwitchDeled` 回流 |

注意第 4 步：策略子系统不直接接收故障事件，只收状态变化通知。故障因此天然被序列化到状态提交点之后，不存在“策略先于拓扑更新看到故障”的竞态。

[返回目录](#目录)

## 7 系统实现方法参考

本节为实现参考（informational），不构成规范性约束。实现方 **MAY** 采用其他等效方案。

### 7.1 OpenINC 协议

#### 7.1.1 消息公共头

```protobuf
message CtrlHeader {
    uint16  version;        // OpenINC 线编码 = 0x0024；文档版本 v1.2
    uint16  msg_type;
    uint32  length;         // 报文总长（含头），字节
    uint64  xid;            // 事务 ID；应答回填同值
    uint32  src_node_id;
    uint32  dst_node_id;
    uint64  timestamp_ns;
    uint8   flags;          // ACK_REQ | URGENT
    uint8   reserved[3];
}
```

`msg_type` 编码空间：`0x0000-` 会话；`0x0100-` 能力；`0x0200-` 拓扑；`0x0300-` 配置下发；`0x0400-` 状态读取；`0x0500-` 异步事件；`0xF000-` 厂商私有。

版本说明：本组三册文档统一为 v1.2；OpenINC 公共头的 version 线编码仍为 `0x0024`。文档版本与线编码是两个不同标识，**MUST NOT** 从 v1.2 推导或替换为 `0x0012`。

#### 7.1.2 RPC 接口定义

Hello 仅由 IncManagerService 提供，由 IncAgent / CommLib 主动调用。Echo 在两侧服务中均提供，支持 [3.3.1 节](#331-交换机--主机建连)的双向保活；连接仍由节点主动建立。

若采用 [7.1.1 节](#711-消息公共头)所示固定头封装，按字段顺序紧凑排列时头长为 36 字节，不含编译器填充。`length` 包括头和该帧的消息体。接收方先校验长度下界、双方约定的上限和版本，再收齐帧并按约定的类型解码。每个在途请求以 `xid` 关联响应，流式响应需能识别同一请求的结束。采用自带分帧的 RPC 框架时，须明确公共头字段的等效承载方式，不能把示例结构体直接拼到框架帧前。

```protobuf
// —— 节点侧实现，IncManager 调用 ——
service IncNodeService {
    rpc Echo              (EchoRequest)       returns (EchoReply);
    rpc GetCapabilities   (CapabilityRequest) returns (CapabilityReply);
    rpc EmitLldp          (EmitLldpRequest)   returns (Ack);          // 仅交换机 / 主机端口
    rpc ApplyRules        (RuleBatch)         returns (RuleBatchAck); // 仅 IncAgent
    rpc ApplyHostConfig   (HostConfig)        returns (HostConfigAck);// 仅 CommLib
    rpc ReadState         (ReadStateRequest)  returns (stream ReadStateReply);
}

// —— IncManager 侧实现，节点调用 ——
service IncManagerService {
    rpc Hello             (HelloRequest)      returns (HelloReply);
    rpc ReportAsync       (AsyncEvent)        returns (Ack);   // 端口状态、LLDP 收报、数据面故障
    rpc Echo              (EchoRequest)       returns (EchoReply); // 节点发起保活
    rpc CommunicatorCreate(CreateRequest)     returns (CreateReply);   // 仅 CommLib
    rpc CommunicatorJoin  (JoinRequest)       returns (JoinReply);     // 仅 CommLib
    rpc CommunicatorLeave (LeaveRequest)      returns (LeaveReply);    // 仅 CommLib
}
```

#### 7.1.3 关键消息

`max_fanin` 是交换机在本机安装规则时使用的能力上限，不属于 `CapabilityReply`。控制器不能将端点总数上限等同于单个聚合点的最大扇入度。设备校验失败时按规则批次的失败与回滚流程处理。

```protobuf
message CapabilityReply {
    uint32 node_id;  enum { SWITCH, HOST } node_role;
    bitmask supported_modes, supported_primitives, supported_data_types, supported_reduce_ops;
    bool    reproducible_capable;
    uint32  sram_total_bytes, sram_min_rb_bytes, sram_alignment;
    uint32  max_groups, max_endpoints, max_pipes, payload_mtu_max;
    repeated PortInfo ports;          // port_id, mac, ip, speed_bps, oper_state
}

message EmitLldpRequest { uint32 port_id; bytes tlv_payload; }   // TLV 内含本节点与本端口标识

message AsyncEvent {
    enum { PORT_STATUS, LLDP_RECEIVED, CONTEXT_FAULT, GROUP_TIMEOUT,
           LINK_DEGRADED, RESOURCE_ALERT } type;
    uint32 node_id, port_id;
    // LLDP_RECEIVED 专用：报文里携带的对端标识
    uint32 peer_node_id, peer_port_id;
    bytes  detail;
}

message RuleBatch {                    // 一个节点上、一个类别的一批变更
    uint64 gid;
    enum { RB, CTX, EP, TBL } category;     // 与 CRT_SwitchCfg / DSTR_SwitchDel 上下文的 category 一致
    repeated RbAlloc        rb_allocs;      // category == RB
    repeated ContextMod     contexts;       // category == CTX
    repeated EndpointConfig endpoints;      // category == EP
    repeated PipeConfig     pipes;          // category == EP（仅 Mode-III）
    repeated TableEntryMod  table_entries;  // category == TBL
    bool    is_delete;                      // 置位时表示删除该类别的对象
}
// 类别之间的先后由网络管理子系统的发布次序决定，本消息内不再表达顺序（3.3.4 节）

message HostConfig {
    uint64 gid;  uint32 rank_id;
    IpQp   peer_switch_ep;      // 首跳交换机端点
    uint32 local_qp, psn_init;  // 本 rank 端点 QP 与初始序列号
    uint32 window_w, array_n;   // 端侧窗口与状态数组长度
    uint8  mode, primitive, data_type, reduce_op;
    uint32 mtu;  bool reproducible;
    bool   is_delete;
}
```

`window_w` 以消息计，`array_n` 以报文槽计。每条消息最大报文数 `M` 由部署时的分片约定确定，不从总数据长度或 MTU 单独推断。控制器、主机和交换机必须使用一致的上界。无法确认上界或容量不足时不得启用该配置。

#### 7.1.4 第 3 节各服务的伪代码

```text
// publish(type, ctx) / on_message(type, msg) 即 2.2 节定义二的发布 / 订阅，经状态事件子系统（7.2 节）
// 3.3.1 建连与保活（OpenINC 子系统侧）
on_new_connection(conn):
    hello = conn.recv()
    // 由受信任的节点登记信息核对连接身份与 UUID，得到 node_id。若携带源节点编号，也须一致。
    node_id = resolve_verified_node(conn, hello.node_uuid)
    if node_id is None: conn.close(); return
    ver = highest_common(hello.versions, LOCAL_VERSIONS)
    if ver is None: conn.send(HelloReply(accepted=false)); conn.close(); return
    conn.send(HelloReply(negotiated_version=ver, accepted=true))
    sessions[node_id] = Session(conn, ver, node_id=node_id, uuid=hello.node_uuid,   // 连接表按 node_id 索引
                                      role=hello.role, state=ACTIVE, last_echo=now())
    publish("INIT_NodeJoin", {node_id: node_id, role: hello.role,
                              negotiated_version: ver, node_uuid: hello.node_uuid})

every ECHO_INTERVAL:
    for s in sessions.values():
        if s.state != ACTIVE: continue
        s.conn.send(EchoRequest())
        if now() - s.last_echo > ECHO_INTERVAL * ECHO_FAIL_MULT:
            s.state = DOWN
            publish("EXPT_NodeDiscon", {node_id: s.node_id, role: s.role,
                                         reason: "echo_timeout"})

// 3.3.2 能力上报
on_message("INIT_CapReq", ev):
    reply = sessions[ev.node_id].call(GetCapabilities())
    publish("INIT_CapReply", {node_id: ev.node_id, caps: reply})

// 3.3.3 拓扑探索
on_message("INIT_LldpSend", ev):
    tlv = encode_lldp_tlv(node_id=ev.node_id, port_id=ev.port_id)
    sessions[ev.node_id].call(EmitLldp(port_id=ev.port_id, tlv_payload=tlv))

on_async(AsyncEvent LLDP_RECEIVED as e):          // 收报端上报
    publish("INIT_LldpRecv", {node_id: e.node_id, port_id: e.port_id,
                             peer_node_id: e.peer_node_id, peer_port_id: e.peer_port_id})

// 3.3.4 交换机规则下发：CRT_SwitchCfg（安装）/ DSTR_SwitchDel（删除），每节点每类别一条消息，
// OpenINC 按收到次序逐条执行，不重排、不解析业务语义；结果以 CRT_SwitchCfged / DSTR_SwitchDeled 回流
on_message("CRT_SwitchCfg", msg):  apply_rules(msg, reply_type="CRT_SwitchCfged")
on_message("DSTR_SwitchDel", msg): apply_rules(msg, reply_type="DSTR_SwitchDeled")
apply_rules(msg, reply_type):
    ack = sessions[msg.node_id].call(ApplyRules(msg.batch))
    publish(reply_type, {gid: msg.gid, node_id: msg.node_id, category: msg.category,
                         ok: ack.ok, error: ack.error})

// 3.3.5 主机配置：CRT_HostCfg（下发）/ DSTR_HostDel（删除），逐主机一条消息；
// 结果以 CRT_HostCfged / DSTR_HostDeled 回流
on_message("CRT_HostCfg", msg):  apply_host(msg, reply_type="CRT_HostCfged")
on_message("DSTR_HostDel", msg): apply_host(msg, reply_type="DSTR_HostDeled")
apply_host(msg, reply_type):
    ack = sessions[msg.host_id].call(ApplyHostConfig(msg.config))
    publish(reply_type, {gid: msg.gid, rank_id: msg.config.rank_id, ok: ack.ok})

// 3.3.6 节点配置读取
on_message("AUDIT_Request", ev):
    chunks = []
    for reply in sessions[ev.node_id].call_stream(ReadState(ev.filter)):
        chunks.append(reply)
    publish("AUDIT_Reply", {node_id: ev.node_id, objects: merge(chunks)})
```

### 7.2 消息发布与订阅

状态事件子系统的消息总线采用发布订阅系统，本文档用 Redis Pub/Sub 举例，与 [7.3 节](#73-持久状态存储redis-与-inc_db)的状态存储共用同一个 Redis 实例。

#### 7.2.1 通道与消息约定

- 每种消息类型一个通道，通道名 = `inc:` + 消息类型小写，如 `inc:init_nodejoin`、`inc:crt_groupcfg`；按前缀订阅（`PSUBSCRIBE inc:crt_*`）即可收齐一个工作流程的全部消息；
- 消息为 JSON 或 Protobuf 编码的信封，**MUST** 含 `type`（消息类型）、`msg_id`（单调递增）、`ts_ns`、`source`（发布方子系统）四个公共字段，加 `ctx`（消息上下文，内容随类型而定，见 [7.2.2 节](#722-消息类型目录)）；
- Redis Pub/Sub 是 at-most-once：订阅者掉线期间的消息会丢失。因此消息 **MUST NOT** 承载不可重建的信息 —— 所有关键状态都在状态事件子系统里，订阅者重连后读取状态补齐即可（处于 `PENDING` 的 `GroupRequest` 由网络管理子系统重发 `CRT_GroupJoinN` / `DSTR_GroupN`）。

若实现方需要不丢投递，**SHOULD** 改用 Redis Streams（`XADD` / `XREADGROUP`），代价是需要消费确认与裁剪策略。

#### 7.2.2 消息类型目录

消息类型由工作流程前缀和语义名组成，见 [2.2 节](#22-incmanager-的子系统)定义二。下表给出各类型的发布方、订阅方及含义。

##### INIT　系统初始化（2.4 节、图3）

**消息流向与含义**

| 类型 | 发布方 → 订阅方 | 含义 |
| --- | --- | --- |
| `INIT_NodeJoin` | OpenINC → 网络管理 | 节点已建连 |
| `INIT_CapReq` | 网络管理 → OpenINC | 请求能力上报 |
| `INIT_CapReply` | OpenINC → 网络管理 | 能力已上报 |
| `INIT_LldpSend` | 网络管理 → OpenINC | 请求发出 LLDP |
| `INIT_LldpRecv` | OpenINC → 网络管理 | 收到 LLDP |
| `INIT_TopoChanged` | 网络管理 → 用户策略 | 物理状态已收敛 |

**消息上下文与关联条款**

| 类型 | 上下文 | 对应 |
| --- | --- | --- |
| `INIT_NodeJoin` | `node_id`, role, `negotiated_version`, `node_uuid` | [3.3.1](#331-交换机--主机建连) |
| `INIT_CapReq` | `node_id` | [3.3.2](#332-交换机--主机能力上报) |
| `INIT_CapReply` | `node_id`, 完整 `CapabilityReply` | [3.3.2](#332-交换机--主机能力上报) |
| `INIT_LldpSend` | `node_id`, `port_id` | [3.3.3](#333-拓扑探索) |
| `INIT_LldpRecv` | `node_id`, `port_id`, `peer_node_id`, `peer_port_id` | [3.3.3](#333-拓扑探索) |
| `INIT_TopoChanged` | 节点数、链路数 | [2.4](#24-工作流程系统初始化)、[4.2.4](#424-网络管理子系统主动通知) |

##### CRT　通信组创建（2.5 节、图4）

**消息流向与含义**

| 类型 | 发布方 → 订阅方 | 含义 |
| --- | --- | --- |
| `CRT_GidReq` | OpenINC → 网络管理 | 建组请求 |
| `CRT_GidReply` | 网络管理 → OpenINC | 建组应答 |
| `CRT_GroupJoin` | OpenINC → 网络管理 | 入组请求 |
| `CRT_GroupJoinN` | 网络管理 → 用户策略 | 请求放置 |
| `CRT_GroupCfg` | 用户策略 → 网络管理 | 放置事务已提交 |
| `CRT_SwitchCfg` | 网络管理 → OpenINC | 交换机配置下发 |
| `CRT_SwitchCfged` | OpenINC → 网络管理 | 交换机配置结果 |
| `CRT_HostCfg` | 网络管理 → OpenINC | 主机配置下发 |
| `CRT_HostCfged` | OpenINC → 网络管理 | 主机配置结果 |
| `CRT_GroupBuilt1` | 网络管理 → 用户策略 | 建组完成 |
| `CRT_GroupBuilt2` | 网络管理 → OpenINC | 入组应答 |

**消息上下文与关联条款**

| 类型 | 上下文 | 对应 |
| --- | --- | --- |
| `CRT_GidReq` | `rpc_ctx`, 建组参数 | [2.5](#25-工作流程运行时通信组创建) |
| `CRT_GidReply` | `rpc_ctx`, gid 或失败原因 | [2.5](#25-工作流程运行时通信组创建) |
| `CRT_GroupJoin` | `rpc_ctx`, gid, `rank_id`, 端点信息 | [2.5](#25-工作流程运行时通信组创建) |
| `CRT_GroupJoinN` | `req_id`, gid, 建组参数, 全体成员的 `<rank, node_id, 端点>` | [4.2.4](#424-网络管理子系统主动通知) |
| `CRT_GroupCfg` | `req_id`, gid, `txn_id`；失败时 `reason_code` | [第 5 节](#5-用户策略子系统参考设计) |
| `CRT_SwitchCfg` | gid, `node_id`, category,`RuleBatch` | [3.3.4](#334-交换机规则下发) |
| `CRT_SwitchCfged` | gid, `node_id`, category, ok, 错误码 | [3.3.4](#334-交换机规则下发) |
| `CRT_HostCfg` | gid, `host_id`,`HostConfig` | [3.3.5](#335-主机配置) |
| `CRT_HostCfged` | gid, `rank_id`, ok, reason | [3.3.5](#335-主机配置) |
| `CRT_GroupBuilt1` | `req_id`, gid,`DONE` / `FAILED`, `reason_code` | [4.2.4](#424-网络管理子系统主动通知) |
| `CRT_GroupBuilt2` | `rpc_ctx` 列表, ok 或失败原因 | [2.5](#25-工作流程运行时通信组创建) |

##### DSTR　通信组销毁（2.6 节、图5）

**消息流向与含义**

| 类型 | 发布方 → 订阅方 | 含义 |
| --- | --- | --- |
| `DSTR_GroupLeave` | OpenINC → 网络管理 | 离组请求 |
| `DSTR_GroupN` | 网络管理 → 用户策略 | 请求回收 |
| `DSTR_GroupDel` | 用户策略 → 网络管理 | 回收事务已提交 |
| `DSTR_HostDel` | 网络管理 → OpenINC | 主机配置删除 |
| `DSTR_HostDeled` | OpenINC → 网络管理 | 主机配置删除结果 |
| `DSTR_SwitchDel` | 网络管理 → OpenINC | 交换机配置删除 |
| `DSTR_SwitchDeled` | OpenINC → 网络管理 | 交换机配置删除结果 |
| `DSTR_GroupDeled1` | 网络管理 → 用户策略 | 销毁完成 |
| `DSTR_GroupDeled2` | 网络管理 → OpenINC | 离组应答 |

**消息上下文与关联条款**

| 类型 | 上下文 | 对应 |
| --- | --- | --- |
| `DSTR_GroupLeave` | `rpc_ctx`, gid, `rank_id` | [2.6](#26-工作流程运行时通信组销毁) |
| `DSTR_GroupN` | `req_id`, gid, 退出的 rank 列表, 是否整组销毁 | [4.2.4](#424-网络管理子系统主动通知) |
| `DSTR_GroupDel` | `req_id`, gid, `txn_id` | [第 5 节](#5-用户策略子系统参考设计) |
| `DSTR_HostDel` | gid, `host_id`,`HostConfig`（`is_delete` 置位） | [3.3.5](#335-主机配置) |
| `DSTR_HostDeled` | gid, `rank_id`, ok | [3.3.5](#335-主机配置) |
| `DSTR_SwitchDel` | gid, `node_id`, category,`RuleBatch`（`is_delete` 置位） | [3.3.4](#334-交换机规则下发) |
| `DSTR_SwitchDeled` | gid, `node_id`, category, ok, 错误码 | [3.3.4](#334-交换机规则下发) |
| `DSTR_GroupDeled1` | `req_id`, gid,`DONE` / `FAILED`, `reason_code` | [4.2.4](#424-网络管理子系统主动通知) |
| `DSTR_GroupDeled2` | `rpc_ctx` 列表, ok | [2.6](#26-工作流程运行时通信组销毁) |

##### EXPT　运行时异常事件（6.2 节）

**消息流向与含义**

| 类型 | 发布方 → 订阅方 | 含义 |
| --- | --- | --- |
| `EXPT_NodeDiscon` | OpenINC → 网络管理 | 节点失联 |
| `EXPT_PortStatus` | OpenINC → 网络管理 | 端口状态变化 |
| `EXPT_NodeAsync` | OpenINC → 网络管理 | 数据面异步事件 |
| `EXPT_PhyChange` | 网络管理 → 用户策略 | 物理状态变化 |

**消息上下文与关联条款**

| 类型 | 上下文 | 对应 |
| --- | --- | --- |
| `EXPT_NodeDiscon` | `node_id`, role, reason | [3.3.1](#331-交换机--主机建连) |
| `EXPT_PortStatus` | `node_id`, `port_id`, `oper_state` | [3.3.2](#332-交换机--主机能力上报) |
| `EXPT_NodeAsync` | `node_id`, 类型, detail | [3.3.2](#332-交换机--主机能力上报)、[4.2.1](#421-网络管理子系统订阅-openinc-子系统的消息) |
| `EXPT_PhyChange` | 变更的 `node_id` / `port_id` / `link_id` 列表, 变更类型 | [4.2.4](#424-网络管理子系统主动通知)、[6.2](#62-故障检测和转移) |

故障后的重建复用 `CRT_GroupCfg` 起的建组序列（用户策略子系统写入新的放置事务后发 `CRT_GroupCfg`，至 `CRT_GroupBuilt1` 止）；降级复用 `DSTR_GroupDel` 起的销毁序列（[6.2 节](#62-故障检测和转移)）。

##### AUDIT　一致性检查（6.1 节）

**消息流向与含义**

| 类型 | 发布方 → 订阅方 | 含义 |
| --- | --- | --- |
| `AUDIT_Request` | 网络管理 → OpenINC | 读取节点配置 |
| `AUDIT_Reply` | OpenINC → 网络管理 | 节点配置读取结果 |
| `AUDIT_Alert` | 网络管理 → 用户策略 | 一致性告警 |

**消息上下文与关联条款**

| 类型 | 上下文 | 对应 |
| --- | --- | --- |
| `AUDIT_Request` | `node_id`, 对象类型过滤 | [3.3.6](#336-节点配置读取) |
| `AUDIT_Reply` | `node_id`, 对象列表（可分片，带 `seq` 与 `MORE` 标志） | [3.3.6](#336-节点配置读取) |
| `AUDIT_Alert` | 告警类型, gid, `node_id`, 对象类型, 期望值, 实际值 | [6.1](#61-配置与状态一致性检查) |

`CRT_SwitchCfg` / `DSTR_SwitchDel` 每节点每类别发一条，类别之间的先后由发布次序表达（[3.3.4 节](#334-交换机规则下发)表）。OpenINC 子系统只按收到次序执行，不解析载荷语义、不重排。

#### 7.2.3 消息与状态的分工

消息只承载"有什么变了、请做什么"以及定位变更的键（`req_id`、`gid`、`txn_id`、`node_id`），不承载状态本身 —— 接收方收到后经 [2.3.5 节](#235-状态读写接口)的读接口取一致快照，算完再经事务写回。这样即使消息丢失，下一次消息或下一轮巡检仍能收敛；也保证任何订阅者看到的都是提交后的状态。

### 7.3 持久状态存储：Redis 与 INC_DB

状态事件子系统的存储同时有两个要求：持久化写入（事务、引用完整性、重启恢复）与消息总线（[7.2 节](#72-消息发布与订阅)）。

三个候选存储基座的对比：PostgreSQL 功能最完善，但开销较大；Redis / SQLite 开销小，但需要自行补齐缺失的特性。

| 比较项 | Redis | SQLite | PostgreSQL |
| --- | --- | --- | --- |
| 事务 | 弱，只保证命令连续执行，无回滚 | 完整 ACID | 完整 ACID |
| 引用完整性 | 无 | 外键约束 | 外键约束 + 更强的约束表达 |
| 复杂查询 | 无 | SQL | SQL，含递归查询与物化视图 |
| 变更订阅 | 原生（Pub/Sub、keyspace 通知） | 无，需应用层实现 | `LISTEN` / `NOTIFY`，随事务提交投递 |
| 部署形态 | 独立服务 | 嵌入式，单文件 | 独立服务 |
| 崩溃持久性 | RDB / AOF，非严格 | WAL，严格 | WAL，严格 |
| 适合角色 | 事件通道、只读缓存 | 单进程下的权威存储 | 多进程下的权威存储 |

**本册建议使用 Redis，理由**：

1. 状态与消息总线落在同一个进程里，状态事件子系统只依赖一个外部组件；
2. 与[《控制平面（交换机）》](03-switch-control.md)采用的 SONiC 数据库栈（`CONFIG_DB` / `APPL_DB` / `STATE_DB` 皆为 Redis）同一技术路线，实现与运维经验可复用；
3. 开销小、部署形态简单；
4. 缺失的事务语义（回滚、引用完整性）由状态事件子系统在提交脚本中补齐（[7.3.2 节](#732-事务引用完整性与变更集)）。

其余两种基座（SQLite + 自研订阅；PostgreSQL 的 `LISTEN` / `NOTIFY`）仍为可选实现。

#### 7.3.1 INC_DB 逻辑库与键命名

在 Redis 中创建名为 `INC_DB` 的逻辑库（沿用 SONiC 的 `database_config.json` 约定：名称 `INC_DB`，分隔符 `|`，库编号由实现方分配、不与 SONiC 既有库冲突）。每个状态对象一个 Redis Hash，键 = 表名 `|` 主键各字段，Hash 字段名与 [2.3.2](#232-物理状态数据结构)–[2.3.4 节](#234-视图状态数据结构)的数据结构逐项对应：

```text
# 物理状态（PHY）
PHYSICAL_NODE|<node_id>                  type, uuid, sram_total_bytes, supported_modes, ..., oper_state
NODE_PORT|<node_id>|<port_id>            mac, ip, speed_bps, oper_state
LINK|<link_id>                           endpoint_a, endpoint_b, bandwidth_bps, state, last_seen_ts

# 配置状态（CFG）
GROUP_REQUEST|<req_id>                   gid, type, state, rank_id, join_params, rpc_ctx,
                                         joined_count, expected_count, reason_code
INC_TREE|<gid>                           policy_id, mode, primitive, data_type, reduce_op,
                                         tenant_id, job_id, member_count, state
TREE_NODE|<gid>|<tree_node_id>           node_id, is_root
ENDPOINT|<gid>|<tree_node_id>|<ep_id>    node_id, port_id, qp, psn_init, send_state, recv_state, rank_id
TREE_EDGE|<gid>|<edge_id>                ep_a, ep_b
LOOKUP_RULE|<gid>|<node_id>|<rule_id>    match_tuple, match_opcode, invocation, class,
                                         ctx, ep, fanin, outs
SRAM_RANGE|<gid>|<node_id>               rb_id, offset_bytes, length_bytes, layout, oversubscribed
HOST_RULE|<gid>|<rank_id>                 host_id, local_qp, psn_init, peer_switch_ep, window_w, array_n

# 视图状态（VIEW）
NODE_RULE_VIEW|<node_id>                 rules, rule_count, capacity_used_ratio
NODE_SRAM_VIEW|<node_id>                 allocated_ranges, free_ranges, free_bytes,
                                         largest_free_block, oversubscribed_bytes
LINK_LOAD_VIEW|<link_id>                 tree_edges, reserved_bps, available_bps, path_width

# 事务变更集（TXN）
TXN|<txn_id>                             writer, ts_ns, mutations
                                         （JSON 列表：op、键、提交前镜像、提交后镜像）
TXN_SEQ                                  单调递增计数器（INCR），提交时取号
INC_DB_META|schema                       schema_version, separator, db_id

# 消息总线（与 7.2.1 节同一实例）
inc:<消息类型小写>                        Pub/Sub 通道，如 inc:init_nodejoin、inc:crt_groupcfg
```

列表型字段（`ports[]`、`tree_nodes[]`、`rules[]`、`layout[]` 等）以 JSON 数组存于 Hash 字段中；引用型字段存被引用对象的键。

#### 7.3.2 事务、引用完整性与变更集

Redis 的 `MULTI` / `EXEC` 只保证命令连续执行、没有回滚，因此 [2.3.5 节](#235-状态读写接口)的事务语义由状态事件子系统以 Lua 脚本（`EVAL`）在 Redis 服务端原子实现：

1. `BeginTxn`：在状态事件子系统进程内开一个暂存区；`Write` 只累积 `ObjectMutation`，不触达 Redis；
2. `CommitTxn`：把整批 mutation 与写入方身份交给提交脚本。脚本依次做 —— 写权限检查（[2.3.1 节](#231-三类状态概览)）→ 引用完整性检查（[2.3.3 节](#233-配置状态数据结构)五条约束，逐条对照库内当前数据）→ 任一失败即返回冲突原因、不改库 → 全部通过则 `INCR TXN_SEQ` 取 `txn_id`，写入各对象的 Hash，重算受影响的视图对象（`NODE_RULE_VIEW` / `NODE_SRAM_VIEW` / `LINK_LOAD_VIEW`）一并写入，并把 mutation 列表连同提交前镜像写入 `TXN|<txn_id>`；
3. `AbortTxn`：丢弃暂存区。

脚本原子执行，两个并发提交在 Redis 内串行化，后者看到前者的结果 —— 这就是 [2.3.5 节](#235-状态读写接口)"提交是唯一定序点"的实现。变更集按 `TXN_RETAIN` 到期后由状态事件子系统清理。

#### 7.3.3 持久化与重启恢复

- 开启 AOF（`appendfsync everysec`）并定期 RDB 快照；视图状态可重算，**MAY** 不落盘（加载后由状态事件子系统重算）；
- IncManager 重启：状态事件子系统加载 `INC_DB` → 网络管理子系统读取物理状态与配置状态、对 `PENDING` / `RESOLVED` 的 `GroupRequest` 恢复编排（[4.1 节](#41-子系统状态)）→ 对每个重连节点通过 `AUDIT_Request` 发起一次配置读取并做一致性检查（[6.1 节](#61-配置与状态一致性检查)）。

状态读写与消息的对应关系（对应第 [4](#4-网络管理子系统)、[5](#5-用户策略子系统参考设计)、[6](#6-系统稳健性) 节）：

| 操作 | 接口 | 随后发布的消息 |
| --- | --- | --- |
| 用户策略读三类状态 | `ReadPhysical` / `ReadConfig` / `ReadView`（[2.3.5](#235-状态读写接口)） | 无 |
| 用户策略写配置状态 | `BeginTxn` / `Write` / `CommitTxn`（[2.3.5](#235-状态读写接口)） | 由用户策略子系统发 `CRT_GroupCfg` / `DSTR_GroupDel` |
| 网管写物理状态 | 同上 | 由网络管理子系统发 `INIT_TopoChanged`（初始化）或 `EXPT_PhyChange`（运行期） |
| 网管写配置状态（请求状态机） | 同上 | 到达终态时发 `CRT_GroupBuilt1` / `DSTR_GroupDeled1` |
| 网管读变更集后 | `ReadTxn`（[2.3.5](#235-状态读写接口)） | 逐节点逐类别发 `CRT_SwitchCfg` / `CRT_HostCfg` / `DSTR_HostDel` / `DSTR_SwitchDel` |
| 一致性巡检发现物理偏差 | 写物理状态（[6.1](#61-配置与状态一致性检查)） | `EXPT_PhyChange` |
| 一致性巡检发现配置偏差 | 不写状态（[6.1](#61-配置与状态一致性检查)） | `AUDIT_Alert` |

[返回目录](#目录)

## 8 安全与多租户隔离

- 信道安全：两类连接 **MUST** 使用 TLS 1.3；节点 **MUST** 以证书或预共享密钥向 IncManager 认证，未认证连接 **MUST** 在 `Hello` 阶段拒绝。
- 租户隔离：每个 `IncTree` 携带 `tenant_id` / `job_id`。不同租户的组 **MUST NOT** 共享上下文与 SRAM 区间；时间复用的超订仅允许在同一租户内（[2.3.3 节](#233-配置状态数据结构)约束 3）。
- 配额：每租户可配置最大并发组数、最大 SRAM 总占用、最大树深；超限时 `Eligible` 失败。
- 建组鉴权：`CommunicatorCreate` / `CommunicatorJoin` **MUST** 校验请求方 `tenant_id`（CommLib 在消息内加入此标识符）与其认证身份一致。

[返回目录](#目录)

## 9 参数与默认值

| 参数 | 缺省 | 说明 |
| --- | --- | --- |
| `AGENT_PORT` | 6675 | IncAgent 连接 |
| `COMMLIB_PORT` | 6676 | CommLib 连接 |
| `ECHO_INTERVAL` | 1 s | 保活周期 |
| `ECHO_FAIL_MULT` | 3 | 超过此倍数判失联 |
| `LLDP_INTERVAL` | 5 s | 拓扑重探周期 |
| `LLDP_FAIL_MAX` | 3 | 连续未刷新判链路 DOWN |
| `GROUP_JOIN_TIMEOUT` | 30 s | 收齐全部 rank 的 Join 的超时 |
| `GROUP_LEAVE_TIMEOUT` | 30 s | 收齐全部 rank 的 Leave 的超时 |
| `CONFIG_AUDIT_INTERVAL` | 60 s | 一致性巡检周期 |
| `RULE_APPLY_TIMEOUT` | 5 s | 单节点规则下发超时 |
| `POLICY_RECOMPUTE_INTERVAL` | 300 s | 策略子系统周期性重算周期（[第 5 节](#5-用户策略子系统参考设计)，**MAY** 关闭） |
| `TXN_RETAIN` | 1 h | 事务变更集的最短保留期（[2.3.5 节](#235-状态读写接口)） |

资源块尺寸推荐（与[《概况和数据平面》](01-data-plane.md)一致）：Mode-II 覆盖端到端路径 BDP；Mode-III 非可复现取单跳 BDP；Mode-I 与 Mode-III 可复现按扇入倍数放大；超最小粒度时按对齐上调。

[返回目录](#目录)

## 10 与其他两份规范的接口

| 对端规范 | 接口面 | 本册的角色 |
| --- | --- | --- |
| [《概况和数据平面》](01-data-plane.md) | 查询表 / 上下文 / 资源块 / 端点 / 管道的语义，端侧窗口参数 | 本册规定这些对象的集群级分配与下发，以及端侧参数的计算与配置 |
| [《控制平面（交换机）》](03-switch-control.md) | 单台交换机上的配置对象模型 | 本册的 `RuleBatch` 由 IncAgent 翻译为该册的表写入 |

**配置链路**：

```text
CommLib ─ Create/Join ─► IncManager ─ RuleBatch ─► IncAgent ─ INC_* 表 ─► IncOrch ─► ASIC
         本册 2.5/7.1          本册 3.3.4/7.1        《控制平面-交换机》
              │
              └─ HostConfig ─► CommLib（端侧 QP、初始 PSN、窗口）  本册 3.3.5
```

[返回目录](#目录)

## 11 参考文献

1. EPIC: Abstraction and Polymorphism of In-Network Collectives on Ethernet（ACM SIGCOMM'26）。
2. OpenFlow Switch Specification v1.5.1。
3. NOX / POX、Floodlight、OpenDaylight 控制器。
4. RFC 8345, A YANG Data Model for Network Topologies，拓扑状态建模的标准化参照。
5. IEEE 802.1AB (LLDP)，拓扑探索报文格式。
6. SONiC / SAI，配置意图与运行状态分离的工程参照。

[返回本册目录](#目录)　[三册总览](../README.md)　[下一册　控制平面（交换机）](03-switch-control.md)

Copyright © 2026 ETH+ Consortium. All rights reserved.
