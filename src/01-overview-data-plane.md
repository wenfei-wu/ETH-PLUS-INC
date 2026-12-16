# 高通量以太网协议（1.2）

ETH+ In-Network Collective (1.2)

在网计算  第 1 册  概况和数据平面

2026年10月18日

Copyright © 2026 ETH+ Consortium

All rights reserved.

# 第 1 册　概况和数据平面

## 1 范围与术语

### 1.1 范围

本册规定在网计算（In-Network Collective，INC）系统的组成、对应用提供的集合通信服务、报文携带的协议语义，以及交换机参与集合通信的方式。对于三种实现模式，本册分别规定数据结构、处理流程和参数约束。

第 2 节定义三册共用的体系结构、服务模型，以及聚合树和端点的抽象。第 2 册和第 3 册沿用这些定义。

三册分工：

| 册 | 规定内容 | 不规定 |
| --- | --- | --- |
| 本册《概况和数据平面》 | 系统概况与抽象模型；报文格式、流识别与查询表；三种模式的转发与聚合语义、状态、算法与参数 | 抽象对象的配置职责及配置方法 |
| 第 2 册《控制平面-集群》 | 集群控制器 IncManager 的内部子系统；配置下发的责任方、协议及顺序；OpenINC 线协议 | 单台交换机上的配置实现 |
| 第 3 册《控制平面-交换机》 | 一台交换机上 IncAgent 的模块划分、状态存储与工作流程；配置到芯片对象的映射 | 集群级放置与分配；芯片内部实现 |

本册不涉及：控制器与交换机代理的内部实现、放置与资源分配算法、芯片内部微架构、具体编程语言绑定。

本册导读　系统模型　·　报文格式　·　连接终结模式　·　连接转换模式　·　连接增强模式

### 1.2 术语

| 术语 | 含义 |
| --- | --- |
| 在网计算（INC） | 由网络设备（交换机）直接参与集合通信的计算，把规约、复制等操作从端侧卸载到转发路径上 |
| 集合通信 / 原语 | 一组进程间的固定通信模式；本规范直接支持 AllReduce、Reduce、Broadcast 三个基本原语，其余原语由其派生（第 8 节） |
| 通信组 | 参与一次集合通信的全部进程及其网络资源的集合；由控制平面创建与销毁，全局标识为 GID |
| 聚合树（IncTree） | 一个通信组的逻辑拓扑：每个 rank 映射到一个叶节点，非叶节点为网络中的聚合 / 复制点，树指定一个根（2.2 节） |
| 边（Edge）/ 流（Flow） | 边是聚合树上连接两节点的无向逻辑通道，可跨多条物理链路；边上同一方向的数据分组构成一条流 |
| 端点（Endpoint） | 一条边在其某一节点上的落点，由<IP, QP> 二元组定位；持有该流的发送状态与接收状态（2.2 节） |
| 上行 / 下行 | 上行 = 叶向根方向（随路聚合）；下行 = 根向叶方向（随路复制） |
| CommLib | 主机侧通信库：切分张量、施加窗口流控、经标准 RDMA Verbs 收发、组装结果（2.3、4.4 节） |
| IncEngine | 交换机数据平面的在网计算处理单元：查询表 + 算子流水线 + 聚合缓冲 + 管道 |
| IncAgent | 交换机侧控制代理，负责将控制器下发的配置应用于 IncEngine；详见第 3 册 |
| IncManager | 集群控制器：构建聚合树、分配资源、下发配置；详见第 2 册 |
| Mode-I / II / III | 数据平面的三种实现模式：连接终结 / 连接转换 / 连接增强（2.4 节），对应不同能力的交换机 |
| 资源块（RB） | 交换机片上 SRAM 的最小分配单元，承载payload / degree / arrived 等状态数组 |
| 管道（Pipe） | Mode-III 的传输状态抽象：一段带序号窗口的聚合 / 复制通道（7.2 节） |
| 控制分组 / 数据分组 | 控制分组为单包SEND Only with Immediate，承载本次原语的调用参数；数据分组载荷为聚合对象，长度为精准一个 MTU（3.1 节） |

### 1.3 符号表

| 符号 | 含义 |
| --- | --- |
| U | 最大传输单元 MTU，单位为字节 |
| M | 消息长度，单位为 MTU（一个消息为M×U 字节） |
| W | 端侧协议栈滑动窗口长度，单位为消息（一个窗口为M×W×U 字节） |
| N | 通信组在一台交换机上报文抵达数组、聚合缓冲区、聚合度数组等状态数组的长度（各数组长度相同） |
| H | 聚合树深度 |
| D | 聚合树节点度（扇入度参考值） |
| B | 链路（单向）带宽 |
| L | 一跳链路时延 |
| S | 一次原语调用传输的应用数据总量，单位为字节 |
| PSN | RoCE BTH 报文序列号（Packet Sequence Number） |
| FAN-IN | 某聚合点入向端点数（聚合完成判定阈值） |
| r | 报文传输成功率（1-r 为丢包率） |

## 2 业务场景与部署模型

### 2.1 系统体系结构

在网计算（In-Network Collective, INC）系统由交换机的在网计算引擎（IncEngine）、服务器端侧协议栈（CommLib）、控制器（IncManager，含交换机上的代理 IncAgent）构成。本册规定数据平面行为；控制器行为见《控制平面-集群》，单交换机配置对象模型见《控制平面-交换机》。

```mermaid
flowchart TB
 subgraph H1[Host 1]
  A1[GPU / 应用] -->|"(a) data IO via collectives"| C1[CommLib] -->|"(b) message IO via verbs"| N1[RoCE NIC]
 end
 subgraph CP[Control Plane]
  IM[IncManager] -. "(e) 南向控制信道" .-> IA[IncAgent]
 end
 subgraph SW[Switch]
  IA -. "(f) 寄存器 / 查询表配置" .-> IE[IncEngine]
 end
 subgraph H2[Host 2]
  A2[GPU / 应用] -->|"(a) data IO via collectives"| C2[CommLib] -->|"(b) message IO via verbs"| N2[RoCE NIC]
 end
 C1 <-. "(d) 通信组申请 / 销毁、能力查询" .-> IM
 IM <-. "(d) 通信组申请 / 销毁、能力查询" .-> C2
 N1 -->|"(c) 标准 RoCEv2 报文"| IE
 N2 -->|"(c) 标准 RoCEv2 报文"| IE
```

```c
  (a) data IO via collectives —— GPU/应用 与 CommLib 之间：集合通信原语调用（张量粒度）
  (b) message IO via verbs —— CommLib 与 RoCE 网卡之间：标准 RDMA Verbs（消息粒度）
  (c) packet IO —— 网卡与 IncEngine 之间：标准 RoCEv2 报文（报文粒度，UDP 目的端口 4791）
  (d) IncManager 与 CommLib 之间：通信组申请/销毁、能力查询（gRPC，见《控制平面-集群》北向）
  (e) IncManager 与 IncAgent 之间：南向控制信道（见《控制平面-集群》）
  (f) IncAgent 与 IncEngine 之间：寄存器/查询表配置（见《控制平面-交换机》）
  虚线（╎ ╌ ┈）= 控制平面链路与层间接口；实线 = 数据平面链路
  IncManager + IncAgent 构成控制平面；IncEngine 位于网络层，为数据平面的在网计算引擎；
  RoCE NIC 为标准网卡，无硬件改动
```

图 1　在网计算体系结构：分层模型、组件与组件间接口

数据路径由三类组件分层协作：

- CommLib：位于主机端的通信库，北向向应用提供集合通信原语，南向经标准 RDMA Verbs 与网卡交换数据；负责张量切分、应用层窗口流控、结果组装。

- RoCE NIC：位于主机端的网卡，执行标准 RDMA，不做硬件改动，以 RoCEv2 报文与 IncEngine 互操作（含 ACK/NAK 生成）。

- IncEngine：位于交换机的计算组件，报文级解析、聚合/复制、头部改写与转发；按模式可选地承担可靠传输。

控制路径上，IncManager 经 RPC 与 CommLib、IncAgent 协调；IncAgent 以寄存器/表项更新方式配置 IncEngine。数据面与控制面解耦，控制流量经独立信道或带内独立 TC 队列，不与 RDMA 数据竞争。

### 2.2 服务模型

一个并行程序运行时由若干进程组成，每个进程有程序内唯一标识符，称作进程号（rank）。进程间的固定通信模式称作集合通信。

聚合树（IncTree）：一个通信组的逻辑拓扑以聚合树描述。每个 rank 映射到一个叶节点，非叶节点为网络中的聚合/复制点（交换机），树被指定一个根（root）。树上连接两节点的逻辑边（Edge）是无向的，可跨多条物理链路；边上同方向的数据分组构成一条流（Flow）。

```c
端点（Endpoint）：一条边在其两个节点上各有一个端点，由 <IP, QP> 二元组（关联主机网卡或交换机端口）定位。一个节点可连接多条边，这些边在该节点上的端点互不相同。一条流的传输状态由源端点的发送状态与宿端点的接收状态构成；节点内流从一条边到另一条边的路由可描述为从一个端点到另一个端点。聚合树抽象同样适用于以加速器为中心的拓扑（非叶节点位于加速器上）。
```

```mermaid
flowchart TB
 S3["S3 root"] -->|"ep6 ↔ ep5 · 边 (a)"| S1[S1]
 S3 -->|"ep12 ↔ ep11"| S2[S2]
 S1 -->|"ep2 ↔ ep1 · 边 (b)"| R0[rank0]
 S1 -->|"ep4 ↔ ep3"| R1[rank1]
 S2 -->|"ep8 ↔ ep7"| R2[rank2]
 S2 -->|"ep10 ↔ ep9"| R3[rank3]
```

```c
  (1) 根交换机（图顶部）
  (2) 叶交换机（聚合/复制点）
  (3) rank0..3 = 应用进程（叶节点，图底部）
  (a) 一条边（Edge）<ep5, ep6>：可跨多条物理链路；边上每个方向的数据分组各构成一条流（Flow），
      即下行 flow 与上行 flow 共用同一条边
  (b) 一条边 <ep1, ep2>：主机侧端点 ep1 与叶交换机侧端点 ep2 成对
  端点（Endpoint）编号：同一条边的两个端点成对出现 —— ep1-ep2、ep3-ep4、ep5-ep6、ep7-ep8、
                        ep9-ep10、ep11-ep12；奇数端在子节点侧，偶数端在父节点侧
  每个端点由 <IP, QP> 定位，并同时持有发送状态（send_state）与接收状态（recv_state）
  下行（根→叶，即图示箭头方向）：随路复制 —— AllReduce 结果 / Broadcast 数据方向
  上行（叶→根，图示箭头反方向）：随路聚合 —— AllReduce/Reduce 数据方向
```

图 2　聚合树、边、端点（ep1..ep12）与数据流向示例

本标准在网计算部分支持以下六种通信模式（原语），其中前三种为基础原语，后三种由基础原语派生（见第 8 节）：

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
init_group：初始化通信组。经控制器计算通信组路由与资源分配并配置交换机（见《控制平面-集群》）。
close_group：关闭通信组。经控制器删除通信组相关的路由与资源配置规则。
type 支持的数据类型：FP32、FP16、BF16、FP8（明确区分 E4M3FN 与 E5M2）、INT32（及实现可选的 INT16/INT8）；逐值线编码和载荷字节序见 3.1 节 DataType 编码表。
operator 支持的规约算子：sum、min、max。
合法 (type, operator) 组合由交换机能力上报、控制平面取交集。仅支持整型的芯片，CommLib 与控制平面 SHOULD 协商定标/量化方案，否则控制平面 MUST 拒绝该组创建。
```

- 浮点规约默认非可复现（按抵达顺序累加）。若需可复现（确定性加法顺序），IncEngine MUST 先缓存数据、待扇入满后按固定顺序相加，空间开销增大（见 9.4 节）。

### 2.4 数据平面多态模式

同一聚合树抽象由三种交换机实现模式承载，实现方按硬件能力择一或多支持，并可沿“简单 → 复杂”路径演进：

| 模式 | 名称 | 可靠性归属 | 处理粒度 | 关键状态 |
| --- | --- | --- | --- | --- |
| Mode-I | 连接终结（Connection Terminated） | 交换机终结 RoCE 连接，作为应用层参数服务器（PS）维护完整传输态、去重、ACK、消息重组 | 消息（M×U） | 每连接 RoCE 传输态；接收缓冲池RecvPool；消息聚合器 AggMsg[N_m]+degree[N_m]；广播缓冲 BcastMsg[N_m] |
| Mode-II | 连接转换（Connection Translated） | 端到端：交换机仅改写转发，依赖端侧 RoCE 重传；ACK 在反向路径反射/聚合 | 包（MTU） | payload[N]、degree[N]、每端点 arrived[N] |
| Mode-III | 连接增强（Connection Augmented） | 逐跳重传；引入管道（Pipe）抽象管理就绪与窗口 | 包（MTU） | Pipe：payload[N]、degree[N]、psnStart；每端点 epsn、lastAcked、maxPsnSent |

注：多态设计允许同一厂商从简单模式向复杂模式演进（复用模块）；由于工作流程不同，不同模式之间不可互操作——同一通信组内的所有交换机 MUST 运行同一模式。Mode-II 中，上行数据经查重/聚合，满扇入后复制、改写、转发；Mode-III 在此之上增加 ReceiveAck / SendAck / Retransmission 模块； Mode-I 将上述替换为完整协议栈（消息重组 + 连接管理 + 重传）。

IncEngine 被模块化为独立功能模块，运行时模块以当前报文头部检索通信组状态并执行逻辑；以不同方式组合模块即构成不同模式：

```c
状态检索与路由模块：LookupTable、TranslateHeader、Forward；
流传输模块：ReceiveAck、SendAck、Retransmission；
数据（报文载荷）操作模块：CheckDuplicate、AggregateData、RecycleBuffer、ReplicateData；
Mode-I 专用：(De)packetization（消息分组/重组）、HandleAck、ConnectionMgmt。
```

状态与上下文（Context）：一个通信组运行时涉及的全部状态集合称为该组的上下文。组在全集群逻辑上拥有全局上下文，物理上每台交换机仅须安装与其相关的本地上下文。交换机节点上的状态包括：(1) 路由状态——查询报文头部并决定输出端口的规则；(2) 传输状态——每端点出向流的发送状态与入向流的接收状态；(3) 计算状态——暂存中间结果的缓冲区。三类状态均由聚合树抽象中的端点进行描述与检索。

## 3 数据结构

```c
ETH+ 数据平面不引入私有 INC 头，全部语义承载于标准 RoCEv2 报文（区别于 SHARP 的自定义头部和 NetReduce 的 CPU 前置头部方案）。INC 语义通过 (1) 三元组识别通信组、(2) Send with Immediate 的 32-bit 立即数承载控制信息、(3) BTH 字段（OpCode、PSN、Dest-QP）表达。
```

### 3.1 报文格式

```mermaid
flowchart LR
 ETH[Eth Hdr] --> IP["IPv4 Hdr<br/>SIP / DIP"] --> UDP["UDP<br/>dport = 4791"] --> BTH["BTH<br/>OpCode / PSN / Dest-QP"] --> IMM["ImmDt 4B<br/>仅控制分组"] --> PAY["Payload = MTU<br/>聚合 / 复制对象"] --> ICRC[ICRC]
```

```c
  (1) ImmDt：仅控制分组携带（32 位立即数）
  (2) Payload：聚合/复制对象（数据分组载荷，精准一个 MTU）
  通信组识别三元组：(SIP, DIP, Dest-QP)
  随路传输与寻址：BTH.OpCode / BTH.PSN（全局 PSN）/ BTH.Dest-QP
```

图 3　RoCEv2 报文承载结构

```c
数据分组的 Payload MUST 为精准的一个 MTU：聚合槽寻址（idx = PSN % N）以 MTU 为粒度、按 MTU 边界对齐，一个 PSN 恰对应一个聚合槽；长度不足一个 MTU 的尾部数据分组 MUST 由发送侧填充至 MTU 边界（regular collective 中各 rank 的消息长度一致，填充位置相同，填充元素只与填充元素聚合；接收侧 CommLib 按实际数据长度——见 3.1 节 Data Length——截取，填充部分丢弃）。控制分组不参与聚合寻址，不受此约束。
```

通信组识别与 BTH 关键字段。

| 字段 | 位宽 | 含义 / 取值 |
| --- | --- | --- |
| IPv4.SIP / DIP | 32b / 32b | 与Dest-QP 共同组成三元组 (SIP, DIP, Dest-QP)，交换机据此匹配通信组与当前操作上下文。 |
| UDP.dport | 16b | RoCEv2 固定 =4791。 |
| BTH.OpCode | 8b | RoCE 操作码：SEND Only with Immediate(5)=控制分组；SEND(0/1/2/4)=数据；Acknowledge(17)=ACK/NAK。用于流分类。 |
| BTH.Dest-QP | 24b | 目的 QP；转发时由TranslateHeader 改写为下一跳端点 QP。 |
| BTH.PSN | 24b | 全局 PSN。聚合槽寻址idx = PSN % N；叶交换机经 send/recv offset 在全局 PSN 与端侧本地 PSN 间转换。 |
| BTH.AckReq | 1b | RoCE 请求 ACK 标志，沿用标准语义。 |

通信组在查询表内被赋予一个全局组标识（控制平面注入），用于压缩后续各表表项。该标识与控制/交换机两规范中的 GID 对应。

控制分组（控制信令）。

```c
控制分组是单包 SEND Only with Immediate 报文（交换机以其独特 RoCE OpCode 与其他 verbs 区分），在数据传输前发送，通知聚合树各节点本次原语类型、根节点与数据规模。控制信令与后续数据流水线化发送以隐藏时延；它兼作同步分组，保证网络中同一时刻至多存在一个原语的数据分组在处理，从而简化交换机状态。控制信息编码于 32-bit 立即数：
```

| 子字段 | 位宽 | 含义 / 取值 |
| --- | --- | --- |
| Destination Rank | 16b | AllReduce/Broadcast =0xFFFF；Reduce = 目的 rank 号。 |
| Primitive | 2b | 00=AllReduce, 01=Reduce, 10=Broadcast。 |
| Operator | 2b | 00=BARRIER（空载荷）, 01=SUM, 10=MAX, 11=MIN。 |
| Data Type | 4b | 采用本节 DataType 编码表；4 位编码与数据类型一一对应，不直接复用实现库枚举。 |
| Reserved | 8b | 预留，可用于拥塞控制/扩展字段。 |

DataType 编码表（本规范 v1.2 定义，编码占 ImmDt 的 4 位 Data Type 字段）：

| 编码 | 类型 / 元素字节数 | 载荷表示 |
| --- | --- | --- |
| 0x0 | FP32 / 4 | IEEE 754 binary32 |
| 0x1 | FP16 / 2 | IEEE 754 binary16 |
| 0x2 | BF16 / 2 | 1 位符号、8 位指数、7 位尾数；指数偏置 127 |
| 0x3 | FP8 E4M3FN / 1 | 1 位符号、4 位指数、3 位尾数；指数偏置 7；无无穷值，保留 NaN |
| 0x4 | FP8 E5M2 / 1 | 1 位符号、5 位指数、2 位尾数；指数偏置 15；支持无穷值和 NaN |
| 0x5 | INT32 / 4 | 32 位有符号二进制补码 |
| 0x6 | INT16 / 2 | 16 位有符号二进制补码；实现可选 |
| 0x7 | INT8 / 1 | 8 位有符号二进制补码；实现可选 |
| 0x8–0xF | 保留 | 发送端 MUST NOT 使用；接收端不得解释为任一已定义类型 |

载荷字节序：每个多字节元素按网络字节序（大端）发送，元素在缓冲区中的顺序不变；浮点数按上述格式的原始位模式序列化，整型按补码序列化。CommLib 负责本机内存表示与线表示之间的转换，MUST NOT 因主机为小端而直接发送本机字节序。数据分组载荷长度（MTU）及最后一包的有效数据字节数（由 Tail Bytes 确定）MUST 是元素字节数的整数倍；Data Length 仍以 MTU 为单位，MTU 填充遵循本节已有约束。

FP8 格式：E4M3FN 的指数偏置为 7，0x7F / 0xFF 为 NaN，不表示无穷；E5M2 的指数偏置为 15，全 1 指数且尾数为 0 表示无穷、尾数非 0 表示 NaN。两种编码均不代表 FNUZ 格式，也不携带量化比例或缩放因子。FP8 位表示说明参见 https://onnx.ai/onnx/technical/float8.html；本表 4 位编号由本规范定义，不采用 ONNX 的类型编号。

能力与异常：建组时 MUST 为各成员选择同一种已定义且均支持的数据类型；FP8 MUST 明确到 E4M3FN 或 E5M2，禁止以未区分的“FP8”完成协商。保留值、未知值、能力不支持或与组配置不一致的 DataType MUST 被拒绝，不得静默回退或按其他类型聚合；数据面发现此类控制分组时不安装其调用状态，并按既有异常通道报告。控制面、主机与交换机实现均 MUST 按本表转换其内部枚举。

控制分组在 32 位立即数中携带调用参数，在载荷区携带下表所列的控制字段。数据分组的载荷承载参与聚合的数据。

| 载荷字段 | 位宽 | 含义 / 取值 |
| --- | --- | --- |
| Data Length | 32b | 本次原语后续数据的总长度，以 MTU 为单位（即数据分组个数）。 |
| Tail Bytes | 16b | 最后一个数据分组的有效字节数（接收侧截取填充用，见 3.1 节）；整分组时 = MTU。 |
| （预留） | — | 载荷区其余部分预留，供后续扩展。 |

```c
交换机据 (Destination Rank, Primitive, Operator) 即可确定本次操作与出端口，并依据控制分组的 PSN 与 Data Length 推算后续数据分组的合法 PSN 范围 [ctrl.PSN + 1, ctrl.PSN + Data Length]——范围之外的数据分组 MUST 丢弃。控制分组路由与 AllReduce 相同（沿树向根聚合再广播），其作用是排空上一原语的残留重传分组并对齐各节点序列号。若控制分组丢失，交换机 MUST 拒绝处理后续数据分组直至其重传到达；协议安全性由上述合法 PSN 范围保证。
```

### 3.2 交换机查询表

```c
报文进入交换机后先经 LookupTable，返回 (ctx, ep, class, fanin, outs)，即：上下文、入端点、流类别、扇入度、出端点集合。未匹配表项的报文不属于在网计算流量，由交换机默认转发逻辑处理。
```

本节只规定查询表的统一结构与字段语义，三个基本原语如何用这些字段表达路由见 4.2 节；由于 Mode-II 与 Mode-III 的流类别划分不同（前者区分上/下行数据并反射 ACK，后者数据统一为 DATA 类、ACK 由本节点消费），具体表项分类与示例随各自小节给出：Mode-II 见 6.2 节，Mode-III 见 7.3 节；Mode-I 终结连接、按标准 RoCE 五元组匹配，见 5.2 节。

查询表表项的统一结构：

| 字段 | 语义 |
| --- | --- |
| 头部匹配字段 | 报文头部的匹配条件：(SIP, DIP, Dest-QP) 三元组（标识入端点所在流）与 BTH.OpCode（区分控制/数据/ACK）。 |
| 调用 | 当前操作上下文(Primitive, Operator)，由先行控制分组设定（3.1 节）。 |
| 类别（class） | 该流的处理类别，驱动模块流水线走向。取值全集：CTRL、UP_DATA、DOWN_DATA、DATA、ACK、NAK；各模式使用其子集。 |
| 状态 | 该报文关联的本地上下文与入端点(ctx, ep)，据此检索传输/计算状态（2.4 节）。 |
| 扇入（fanin） | 聚合完成判定阈值；非聚合类流为空。 |
| 出端点（outs） | 处理完成后的下一跳端点集合（含改写头部所需连接信息与出端口）；ACK 反射/消费时按模式取值。 |

## 4 整体工作流程

系统整体工作流程分四个阶段：系统初始化、通信组初始化、集合通信调用、通信组销毁。

### 4.1 系统初始化

1、主机启动 CommLib 守护进程，交换机使能 IncEngine；

2、所有实例向 IncManager 报告本地状态（设备能力、端口状态、可用片上 SRAM 等）；

3、IncManager 构建全局拓扑并管理资源（详见《控制平面-集群》）。

### 4.2 通信组初始化与销毁

```c
应用调用 init_group 时：
```

1. 每个主机端点的 CommLib 在入组前本地创建 QP，并通过 CommunicatorJoin 向 IncManager 上报 <IP, QP>。

2. IncManager 计算逻辑聚合树并将其映射到物理网络。它沿用主机上报的 QP，仅为交换机虚拟端点分配 QP 号，并校验各端点的 <IP, QP> 全局唯一。

3. IncManager 为全部 2N+1 种流量模式预计算规则，并为 RoCE 数据报文和 ACK 报文配置转发。N 为组内成员数，流量模式包括 N 个 Reduce、N 个 Broadcast 和 1 个 AllReduce。

4. IncManager 下发配置。主机侧 CommLib 接收流信息，并按配置连接相邻交换机端点（按模式为真连接或伪连接）。交换机侧 IncAgent 将本地路由状态安装到 IncEngine。

```c
5. Mode-II 与 Mode-III 要求所有网卡端点初始化为相同 PSN（可经 ibv_modify_qp() 设定）——二者的聚合槽寻址均依赖全组 PSN 对齐。
注：数据通道全部采用双边 Send/Recv verbs（4.4 节），其报文头部（BTH+ImmDt）不携带 VA/rkey（携带这两个字段的 RETH 头仅出现于单边 RDMA WRITE/READ），接收缓冲由接收端预投递的 Recv WR 决定，故组初始化无需分发 RDMA MR 地址与 rkey。
应用调用 close_group（DestroyGroup）时，IncManager 指示各 IncAgent 删除本地状态与转发规则，随后释放该组的资源预留。
```

查询表中的头部匹配、调用和出端点字段共同确定原语在单台交换机上的路由（见第 3.2 节）。头部匹配字段标识流及入端点，调用字段指定原语和算子，出端点字段指定处理后的下一跳。三个基本原语的路由差异在于上行是否聚合，以及下行结果发送给哪些端点。

```c
  拓扑同图2：叶交换机 S1 的子端点 ep2、ep4 分别接 rank0、rank1，父端点 ep5 接根交换机 S3 的 ep6。
```

```mermaid
flowchart LR
 subgraph AR["(a) AllReduce"]
  A2[ep2] --> AA["聚合点<br/>fanin = 2"]
  A4[ep4] --> AA --> A5[ep5]
  A5 --> A2
  A5 --> A4
 end
 subgraph RD["(b) Reduce：dst = rank0"]
  R2[ep2] --> RA["聚合点<br/>fanin = 2"]
  R4[ep4] --> RA --> R5[ep5]
 end
 subgraph BC["(c) Broadcast：src = rank0"]
  B2[ep2] --> B5[ep5]
  B2 --> B4[ep4]
 end
```

```c
  ▲ = 聚合点（等齐 fanin 个入向报文后才产生一个出向报文）
  三者的头部匹配字段相同，区分它们的是“调用”字段；出端点集合由控制平面在组初始化时预装
```

图 4　三个基本原语在一台叶交换机上的路由（拓扑与端点编号同图2）

```c
据此，叶交换机 S1 的查询表在三个原语下的表项如下（ep1→ep2 表示"由 ep1 发出、在本机由 ep2 收下"的流；* 表示算子任意）：
```

| 序号 | 头部匹配字段 | 调用 | 出端点 |
| --- | --- | --- | --- |
| 1 | ep1→ep2 | AllReduce,* | {ep5} |
| 2 | ep3→ep4 | AllReduce,* | {ep5} |
| 3 | ep6→ep5 | AllReduce,* | {ep2, ep4} |
| 4 | ep1→ep2 | Reduce,rank0 | {ep5} |
| 5 | ep3→ep4 | Reduce,rank0 | {ep5} |
| 6 | ep1→ep2 | Broadcast,rank0 | {ep4, ep5} |

三条规律：

1. 上行的扇入区分了聚合与透传。AllReduce 与 Reduce 的上行扇入等于本机子端点数（本例为 2），报文要等齐才向父端点上送；Broadcast 的上行扇入为 1，源端点的报文直接透传，途中不做规约。

2. 下行的出端点集合区分了复制与单播。AllReduce 与 Broadcast 的下行出端点是全部子端点，做随路复制；Reduce 的下行只有通往目的 rank 的那一个子端点，其余子端点在本原语下没有下行流。

```c
3. 调用字段是表项的区分键。同一条物理流（同一组头部匹配字段）在不同原语下有不同的扇入与出端点，因此表项以 (头部匹配字段, 调用) 联合区分；调用由先行控制分组设定（3.1 节），报文自身不携带原语标识。
控制平面在组初始化时为全部 2N+1 种流量模式（N 个成员：N 个 Reduce + N 个 Broadcast + 1 个 AllReduce）一次性预装表项，运行时不再逐次下发；本例只列出 AllReduce、Reduce(dst=rank0)、Broadcast(src=rank0) 三种作为示例。ACK 类表项按模式另行给出（Mode-II 见 6.2 节，Mode-III 见 7.3 节）。
```

### 4.3 集合通信调用总流程

原语调用执行五步管线（控制信令先行，见 3.1 节）：

1. 切分与流控：CommLib 将张量切分为消息并施加应用层窗口流控，防止交换机缓冲溢出；

2. 标准传输：商用网卡将消息封装为 RoCE 报文发往 IncEngine；

3. 交换机处理：IncEngine 执行聚合、复制或转发；经先行控制分组识别本次集合通信设置，用预配置规则沿聚合树路由报文；

4. 可靠接收：接收侧网卡重组报文并经工作完成事件（WC）通知 CommLib；RoCE ACK/NAK 报文由反向路径上的 IncEngine 处理以管理状态释放（见第 5–7 节）；

5. 完成：CommLib 组装结果并将控制权返回应用。

### 4.4 协议栈与网卡行为

```c
CommLib 窗口流控：采用配对 Send-Recv verbs 做消息粒度流控——单边 Write 不产生确认“结果就绪”的 WC 信号，故不采用。流控通过将 RoCE 未完成 WR 数设为 W 个消息实现（W 为系统参数窗口长度）。
```

```mermaid
sequenceDiagram
 participant S as Sender CommLib
 participant SN as Sender RoCE NIC
 participant RN as Receiver RoCE NIC
 participant R as Receiver CommLib
 Note over S: Window（W messages）
 S->>SN: post send WRs
 SN->>RN: RoCEv2 data packets
 Note over R: recv WRs pre-posted
 RN->>R: receive completions
 R-->>S: window completion / progress
 Note over S,R: 窗口滑动后继续发送后续消息
```

图 5　CommLib 滑动窗口流控（AllReduce）

工作流程（以 AllReduce 为例）：

```c
1. 进程调用 AllReduce 接口，将待传输和规约数据的起始地址、长度传给协议栈；
```

2. 协议栈将数据切分成若干消息，组织消息序列，并先发送控制分组；

3. 协议栈维护滑动窗口，对窗口内消息经 RDMA verbs 提交发送请求，发向通信组聚合树的本地 RDMA 连接 QP；

4. 协议栈监听 QP 完成队列：收到发送完成 CQE 时向后滑动窗口并继续发送新消息；收到接收完成 CQE 时将结果消息内容写入结果缓冲区；

5. 收到最后一个数据消息的发送完成 CQE 后停止发送；待最后一个结果消息的接收完成 CQE 处理完毕，原语调用结束并返回。

RDMA 网卡：南向为标准 RDMA Verbs 卸载。发送侧将消息切分为报文（每报文有自身 PSN）；接收侧将聚合结果报文写入注册内存，完成后提交接收完成 CQE；按标准 RoCE 语义生成 ACK/NAK。

与 RoCE 流量控制和拥塞控制的关系。 ETH+ 流控的含义是“保持在途数据量不超过交换机缓冲”。三种机制自上而下分层且相互独立：

## 5 交换机——连接终结模式（Mode-I）

### 5.1 概述与分层架构

```mermaid
flowchart LR
 subgraph HA[Host / rank]
  CA[CommLib] --> NA[RoCE NIC]
 end
 subgraph SW[Switch]
  RC1["RoCE 连接终结<br/>子边连接"] --> PS["应用层参数服务器 PS"] --> AGG["消息重组与聚合<br/>AggMsg / degree"] --> RC2["RoCE 连接终结<br/>父边连接"]
 end
 subgraph HB[Peer]
  NB[RoCE NIC] --> CB[CommLib]
 end
 NA <-->|"每边独立 RoCE 连接"| RC1
 RC2 <-->|"每边独立 RoCE 连接"| NB
```

图 6　Mode-I 分层架构（应用层 PS + 每边一条被终结的 RoCE 连接）

```c
模块组成：ConnectionMgmt（QP 生命周期）、HandleAck/Retransmission（传输层收发确认与重传）、(De)packetization（报文↔消息的分组/重组）、AggregateData、ReplicateData。处理粒度为消息（M 个 MTU）：须收齐整条消息方可聚合。
```

### 5.2 数据结构（RDMA 缓冲管理）

```c
设本节点扇入度为 FAN-IN（子连接数），消息聚合槽数为 N_m（以消息为单位）；最好设置消息槽数等于单跳时延带宽积（N_m=2BL），若小于2BL则无法接受超量的数据，若大于2BL则浪费存储空间。
```

| 数据结构 | 关联 | 组成与用途 |
| --- | --- | --- |
| 连接上下文 | 每端点 | 一条 RC 连接的 QP 状态（ePSN、未确认报文队列、重传定时器等），由交换机 RoCE 栈维护，语义同标准 RoCE，本规范不重复定义。 |
| recvPayload[FAN-IN][N_m] | 每入端点 | 接收缓冲池：预注册并预投递 N_m×跳数 个消息大小（M×U 字节）的 Recv WR；消息重组由传输层完成，应用层以 Recv 完成事件取得整条消息；消息被消费（聚合）后缓冲立即重新投递。 |
| aggPayload[N_m]、aggDegree[N_m] | 每上下文 | 消息聚合器：N_m 个消息粒度聚合槽（每槽 M×U 字节），槽下标 k = 消息序号 mod N_m；伴随 aggDegree[N_m] 扇入计数。 |
| bcastPayload[N_m]、bcastDegree[N_m] | 每上下文 | 广播缓冲：暂存自父方向收到（或本节点为根时聚合完成）的完整结果消息，直至全部子连接确认；伴随bcastDegree[N_m]记录完成广播的子节点数。 |

```c
缓冲回收规则：aggPayload[k] 和recvPayload[*][k]在向父发送的该消息完成后收到 Send Verb WC（work completion）后清零复用；bcastPayload[k] 在全部子连接发送完成收到Send Verb WC后回收。约束 N_m ≥ 2BL（消息粒度，理由同 9.1 节）。端侧窗口长度建议略大于单跳时延带宽积，即 W ≥ 2BL + ε。
```

### 5.3 AllReduce 原语调用过程（消息粒度）

```c
1. 建连：组初始化时按聚合树建立真实 RC 连接（每条边一条，4.2 节）；交换机为每入端点预投递 W 个 Recv WR；每个交换机节点维护一个长度为N_m的消息滑动窗口，表示目前能接受的消息（和报文）范围。
```

2. 接收：CommLib 以配对 Send-Recv 发送消息（4.4 节）。子节点方向的报文抵达后，如果在滑动窗口范围内，则由本节点 RoCE 传输层完成校验、保序、去重并回 ACK/NAK——应用层经 Recv 完成事件取得的消息保证完整且唯一；如果不在滑动窗口范围内，则丢弃报文。

```c
3. 聚合：如果一个消息完整收齐，IncEngine得到RoCE的WC通知；对消息序号 s 取 k = s mod N_m，执行 aggPayload[k] ⊕=recvPayload[ep][k]、aggDegree[k] += 1。
4. 上送：aggDegree[k] == FAN-IN 时，把消息向父节点发送，发送结束时（由Send Verb WC识别），清空recvPayload[*][k]、aggPayload[k]、aggDegree[k]；更新第 1 步中描述的消息窗口，根节点转第 5 步。
5. 广播：根节点将完整结果消息写入 bcastPayload[k]，向每个子节点发送；中间节点自父方向收到结果消息后同样写入bcastPayload[k]，向每个子节点发送，逐级下行直至主机；发送结束且收到WC消息时，清空bcastPayload[k]和bcastDegree[k]。
```

6. 可靠性：丢包、乱序、重复全部由各跳连接独立的 RoCE 机制（GBN 或 SR 均可）处理；超时重传为保底（9.1 节）。每步幂等性由消息唯一性（传输层去重）保证。

### 5.4 Reduce / Broadcast 原语调用过程

二者为 AllReduce 的单向简化（无双向结果分发）：

- Reduce：仅执行 5.3 节第 1–4 步（聚合方向），最终结果消息经接收者所在连接交付；主机 CommLib 仅执行 Send 或 Recv verbs；

```c
Broadcast：仅执行 5.3 节第 5 步（广播方向），发送者消息沿树经 bcastPayload 复制下行。
```

两原语复用与 AllReduce 相同的预配置连接与路由规则。

### 5.5 参数设置

```c
Mode-I 逐跳流控（每连接独立窗口），缓冲须覆盖单跳带宽时延积（BDP，2BL）。度为 D 的聚合需要 D-1 个（即FAN-IN）接收缓冲、1 个聚合缓冲、1 个广播缓冲，合计约 (D+1)×2BL。Mode-I 天然支持可复现规约（消息缓存齐后可按固定顺序相加）。窗口建议设置为跳数×逐跳空间W=(2H-2)×(D+1)×2BL；可以设置窗口大于此值，并让拥塞控制算法约束实际流量到该边界。
```

## 6 交换机——连接转换模式（Mode-II）

### 6.1 概述与模块

```c
Mode-II 面向交换机厂商提供极简设计：以“连接转换”替代完整传输终结。交换机不维护完整 RoCE 状态，仅改写并转发报文，可靠性依赖端侧主机，保证传输透明性。前提：所有网卡端点初始化为相同 PSN（4.2 节）。模块组成：LookupTable、CheckDuplicate、AggregateData、RecycleBuffer、ReplicateData、TranslateHeader、Forward。
单节点内部，LookupTable 命中后按报文类别把报文注入三条通路之一，三条通路汇入同一条模块流水线的不同位置：
   ┌─────────────────────┐
   │     LookupTable     │
   └──────────┬───┬───┬──┘
      UP_DATA │   │   └───── ACK ─────────┐
              │   └── DOWN_DATA ────┐     │
```

```mermaid
flowchart TB
 L[LookupTable] -->|UP_DATA| CD[CheckDuplicate] --> AD[AggregateData] --> RD[ReplicateData] --> TH1[TranslateHeader] --> F1[Forward]
 L -->|DOWN_DATA| RD2[ReplicateData] --> TH2[TranslateHeader] --> F2[Forward]
 L -->|ACK| AR[ACK Reflect] --> TH3[TranslateHeader] --> F3[Forward]
```

```c
图 7　Mode-II 单节点模块流水线（LookupTable 按报文类别分派到三条通路）
```

### 6.2 状态与查询表

```c
每通信组维护 payload 缓冲（MTU 数组）与 degree 缓冲（计数器数组），长度均为 N；每入端点维护报文抵达位图 arrived[N]。聚合槽寻址采用全局 PSN 取模，无需 SwitchML 式显式 Key 字段——regular collective 满足“元素 index ↔ PSN ↔ 内存地址”三者对齐：
idx  = pkt.PSN % N          // 聚合槽 / 抵达位图 / 聚合度下标
idx2 = (pkt.PSN + M*W) % N  // 待回收槽（RecycleBuffer）
流分类（3.2 节结构在 Mode-II 下的取值）：分类依据 (BTH.OpCode, 入端口是否主端口, 当前操作上下文 Primitive&Operator)：
```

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

以图2 中的叶交换机 S1 为例，其查询表（AllReduce 表项）如下：

| 序号 | 头部匹配字段 | 调用 | 类别 | 状态 | 扇入 | 出端点 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | SendWithImm | — | CTRL | — | — | — |
| 2 | ep1→ep2 | AllReduce,* | UP_DATA | ctx1, ep2 | 2 | {ep5} |
| 3 | ep3→ep4 | AllReduce,* | UP_DATA | ctx1, ep4 | 2 | {ep5} |
| 4 | ep6→ep5 | AllReduce,* | DOWN_DATA | ctx1, ep5 | — | {ep2, ep4} |
| 5 | ep1→ep2, ACK | AllReduce,* | ACK | ctx1, ep2 | — | {ep2}（反射） |
| 6 | ep3→ep4, ACK | AllReduce,* | ACK | ctx1, ep4 | — | {ep4}（反射） |

### 6.3 AllReduce 工作流程

以一台叶交换机（子端点 ep2、ep4 接主机 ep1、ep3，父端点 ep5 接上级 ep6，即 6.2 节示例拓扑）为视角，AllReduce 分四个阶段（多节点全局视图，参照 EPIC 论文图 7；单节点内部的逐模块处理流程见图 7 与 6.6 节算法，对应 EPIC 附录算法 1）：

```mermaid
sequenceDiagram
 participant R0 as rank0 / ep2
 participant R1 as rank1 / ep4
 participant S1 as S1 IncEngine
 participant P as Parent / ep5
 R0->>S1: (a) 上行 DATA，PSN = p
 R1->>S1: (a) 上行 DATA，PSN = p
 Note over S1: CheckDuplicate；AggregateData；degree[p % N] == fanin
 S1->>P: (b) 聚合后的 DATA
 P->>S1: (c) 下行结果 DATA
 S1->>R0: (c) ReplicateData + TranslateHeader
 S1->>R1: (c) ReplicateData + TranslateHeader
 R0-->>S1: (d) ACK
 R1-->>S1: (d) ACK
 S1-->>P: ACK 反射 / 聚合闭环
```

图 8　Mode-II AllReduce 四阶段（(a)(b) 数据面聚合/广播；(c)(d) ACK 反射闭环）

1. CommLib 与控制信令行为同 Mode-I（3.1/4.4 节）；

2. 交换机按头部字段识别上行数据报文并逐模块处理：

```c
1. CheckDuplicate 识别重传：arrived[idx] 已置位者跳过聚合（避免重复累加）；
2. 首传报文由 AggregateData 将载荷规约入 payload[idx]（idx=pkt.psn%N），并将 degree[idx] 加 1；
3. 若聚合未完成（degree[idx] < FAN-IN），丢弃该报文（不转发）；否则将 payload[idx] 写回报文，形成结果报文；
4. ReplicateData 按下一跳克隆报文，TranslateHeader 改写头部字段（源/目的 IP、目的 QP；叶交换机同时做全局 PSN ↔ 本地 PSN 的 offset 换算），Forward 自对应交换机端口发出；
3. 根节点将结果报文下行；各交换机识别下行报文，经 ReplicateData/TranslateHeader/Forward 复制转发至全部子节点；
```

4. 结果报文抵达 RoCE NIC 触发 ACK；该 ACK 由首跳交换机反射回 NIC（改写头部）以致谢上行数据报文。RoCE ACK 为累积确认，即使 ACK 合并亦保证正确。丢包产生的 NAK 与 ACK 同样处理：反射回发送方以触发标准 RoCE 重传。重传情形下，工作流程的每一步均幂等（重复执行不影响结果）。

```c
RecycleBuffer（缓冲循环回收）：payload/degree 长度设为窗口的两倍（2MW 个 MTU）。为以最小交换机 SRAM 支持流式处理，payload 循环使用：聚合完成（degree[idx]==FAN-IN）时，清空 (psn + MW) % (2MW) 处的槽供后续报文使用；该操作安全，因为该槽已在所有发送者的窗口之外。
空聚合：用于 Barrier（空载荷 AllReduce，Operator=BARRIER）与控制分组，仅更新抵达状态与聚合度、不写 payload；抵达满足扇入后转发。
```

### 6.4 Reduce / Broadcast 工作流程

1. Reduce：控制与数据报文处理同 AllReduce；接收者 RoCE NIC 回复 ACK，沿树广播至各发送者；NAK 同理；

```c
2. Broadcast：控制与数据报文沿聚合树发往接收者，各节点复制。接收者向发送者回复 ACK，由树节点随路聚合：ACK 为累积确认，中间节点为每端点维护 ackPsn 记录累积进度，并维护 nodeAckPsn = min(各子节点 ackPsn)；仅当 ACK 推进 nodeAckPsn 时才向上游转发，有效防止 ACK 放大。丢包引起的 NAK 不聚合，直接转发至发送者触发重传。
```

### 6.5 组 PSN 同步

多原语支持的主要挑战是 PSN 漂移：Reduce/Broadcast 等非对称原语使各 rank 序列号漂移，破坏后续 AllReduce 的 PSN（及交换机寻址）对齐。

```c
work-around 方案（单原语组）：强制每组单一原语，复杂操作（如 ReduceScatter）用多个子组实现。该方案增加查询表表项：N 成员的组需配置 2N+1 个 ETH+ 组（N 个 Reduce、N 个 Broadcast、1 个 AllReduce）。考虑到单台交换机仅承载少量本地组及 N 的规模，表项开销可接受；交换机内存按集合通信调用时分复用。
```

- RoCE-Refined 方案：提供北向接口，在非对称操作后手动同步网卡上的序列号。此为最小化硬件改动，保证 Mode-II 在多样流量模式下正确。

### 6.6 算法（规范性伪代码）

```c
struct Pipe {               /* 未用到第 7 节Pipe管道抽象，仅统一名字 */
    mtu_t  payload[N];      /* 聚合缓冲，SRAM */
    int    degree[N];       /* 扇入计数，SRAM */
};
struct EndPoint {
    endpoint_ref_t remote;  /* 对端端点连接信息（IP、QP、出端口） */
    ip_t ip;  qp_t qp;  port_t port;
    bit_t  arrived[N];      /* 报文抵达位图 */
};
struct Context {
    int N;  int W;
    struct EndPoint eps[];
    struct Pipe pipe;
    enum collective;  int root;
    psn_t firstPsn;  psn_t lastPsn;
};
```

```c
while (receive_packet(&pkt)) {
    (ctx, ep, class, fanin, outs) = LookupTable(pkt);
    pkt.idx  = pkt.psn % ctx->N;
    pkt.idx2 = (pkt.psn + ctx->W * ctx->M) % ctx->N;
    if (class == UP_DATA) {
        isDup = CheckDuplicate(pkt, ep);              /* arrived[idx] 测试并置位 */
        if (!isDup) {
            AggregateData(&ctx->pipe, pkt);
        }
        if (ctx->pipe.degree[pkt.idx] < fanin) {
            continue;                                 /* 未满扇入：丢弃，等待其余分支 */
        }
        pkt.payload = ctx->pipe.payload[pkt.idx];     /* 形成结果报文 */
        RecycleBuffer(&ctx->pipe, pkt.idx2, pkt.idx2 + 1);   /* 回收窗口外槽位 */
    }
    for ((pkt1, out) in ReplicateData(pkt, outs)) {   /* 按出端点集合克隆 */
        TranslateHeader(&pkt1, out);
        Forward(pkt1, out->port);
    }
}
```

```c
bool CheckDuplicate(pkt, ep) {
    bool v = ep->arrived[pkt.idx];
    ep->arrived[pkt.idx] = 1;
    return v;
}
```

```c
void AggregateData(pipe, pkt) {
    pipe->payload[pkt.idx] += pkt.payload;            /* 按 Operator 规约 */
    pipe->degree[pkt.idx]  += 1;
}
```

```c
void RecycleBuffer(pipe, start, end) {
    for (int i = start; i < end; i++) {
        pipe->payload[i] = 0;
        pipe->degree[i]  = 0;
    }
}
```

### 6.7 可靠机制兼容性

Mode-II 与 RoCE 两类可靠机制均兼容：

```c
1. Go-Back-N（GBN）：超时与 NAK 触发发送方自首个缺失 PSN 起重传；ETH+ 处理重传保持幂等。可选优化：交换机端点状态维护 epsn（预期 PSN），立即丢弃乱序报文——与接收方逻辑一致（接收方本会对乱序报文回 NAK），并减少交换机缓冲访问开销；
```

2. 选择性重传（SR）：SACK 描述乱序报文区间；ETH+ 交换机与接收缓冲可处理乱序到达。复杂性在 Broadcast 的 ACK 聚合：合并 SACK 区间需计算多区间交集。鉴于数据中心低丢包率及有效的拥塞/流量控制，此类边角情形罕见。若交换机不支持 SACK 区间合并，实现 MAY 在 ACK 聚合时舍弃区间字段、仅保留累积确认号——发送方视角即回退为 GBN 行为：正确性不受影响（累积确认语义保持），代价是乱序场景多重传若干报文。

### 6.8 参数设置

```c
设链路带宽 B、每跳时延 L、聚合树深度 D（此处指树的层数）、协议栈窗口长度 W、交换机各数组长度 N，须满足：
W = 2 × D × L × B        （窗口覆盖端到端路径 BDP）
N ≥ 2 × W                （防止在途 PSN 寻址冲突，见 9.1 节）
空间开销：端到端流控须缓冲全路径 BDP，总量 4(H-1)BL；若支持可复现规约，需为数据报文单独设缓冲，增至 4(H-1)(D+1)BL。
```

## 7 交换机——连接增强模式（Mode-III）

### 7.1 概述

```mermaid
flowchart TB
 L[LookupTable] -->|DATA| CD[CheckDuplicate] --> AD[AggregateData] --> RP[ReplicateData] --> TH[TranslateHeader] --> FW[Forward]
 L -->|ACK| RA[ReceiveAck]
 RA -. "(1) 推进 psnStart" .-> RB[RecycleBuffer]
 CD -. "(2) 就绪后应答" .-> SA[SendAck]
 TH -. "(3) 启动重传计时器" .-> RT[Retransmission]
 RT -->|timer| FW
```

```c
   (1) ReceiveAck：出端点收到 ACK，更新 lastAcked，进而触发 RecycleBuffer 推进 psnStart（7.2 节）
   (2) SendAck：DATA 通过就绪检查后向上游入端点逐跳回 ACK，越界则回 NAK（7.2 节）
   (3) Retransmission：resend 计时器超时后自 lastAcked+1 起重发（7.4 节第 5 条）
   实线为报文实际流经的通路，虚线为触发关系；(1)(2)(3) 为 Mode-III 相对 Mode-II 新增的模块
```

图 9　Mode-III 单节点模块流水线（新增 ACK 收发与逐跳重传，虚线为触发关系）

### 7.2 管道（Pipe）抽象

```c
Mode-III 引入管道抽象来描述上下文和端点状态，在每个交换机跳管理缓冲就绪与传输可靠性。每条管道包含 payload 缓冲与 degree 缓冲（长度均为 N），并维护 psnStart 表示合法 PSN 区间 [psnStart, psnStart+N)。管道关联一个或多个入端点（其数量即 FAN-IN）与一个或多个出端点。
```

```mermaid
flowchart LR
 E1["Endpoint 1<br/>Recv States<br/>arrived[N]<br/>epsn"] -->|data pkt| P["Pipe<br/>payload[N]<br/>degree[N]<br/>psnStart"] -->|aggregated data| EA["Endpoint A<br/>Send States<br/>lastAcked<br/>maxPsnSent<br/>resend timer"]
 E1 -. "ACK / NAK" .-> P
 EA -. ACK .-> P
```

```c
  (1) 就绪检查（接收判定）：pkt.psn ∈ [psnStart, psnStart+N) 时才接收
  (2) 滑动回收（窗口推进）：psnStart = min{ o.lastAcked | o ∈ outgoing } + 1
```

图 10　管道抽象（Pipe）

```c
入端点收到数据报文时，交换机检查缓冲就绪、传输状态与聚合状态：若 PSN 超出合法区间，丢弃报文并回 NAK；否则回 ACK 并继续。若报文在区间内且为首次到达，则执行聚合；否则（重传）丢弃。若该 PSN 聚合度已满，则经 ReplicateData/TranslateHeader 向下游端点发送。
出端点收到 ACK 时，端点更新 lastAcked（其观测到的最大 ACK PSN）；管道据此动态更新 psnStart = min{所有出端点的 lastAcked} + 1，推进滑动窗口并释放缓冲。
```

### 7.3 状态与查询表

```c
每端点状态：配置 (remote, ip, qp, port)——其中 remote 为对端端点引用，即同一条边另一端端点的连接信息（对端 IP、对端 QP），与本端 port（送达对端的交换机出端口）共同用于构造发往对端的报文头部（数据、ACK/NAK 与重传报文均经此寻址）；接收状态 arrived[N]、epsn、所属 fromPipe；发送状态 resend 计时器、lastAcked、maxPsnSent、所属 toPipe。
```

以图2 之交换机 S1 为例，Mode-III 查询表（与 Mode-II 的差异为：数据不分上下行统一为 DATA 类，由管道方向表达；ACK 不再反射而由本节点消费）：

| 序号 | 头部匹配字段 | 调用 | 类别 | 状态 | 扇入 | 出端点 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | SendWithImm | — | CTRL | — | — | — |
| 2 | ep1→ep2 | AllReduce,* | DATA | ctx1, ep2 | 2 | {ep5} |
| 3 | ep3→ep4 | AllReduce,* | DATA | ctx1, ep4 | 2 | {ep5} |
| 4 | ep6→ep5 | AllReduce,* | DATA | ctx1, ep5 | 1 | {ep2, ep4} |
| 5 | ep1→ep2, ACK | AllReduce,* | ACK | ctx1, ep2 | — | — |
| 6 | ep3→ep4, ACK | AllReduce,* | ACK | ctx1, ep4 | — | — |
| 7 | ep6→ep5, ACK | AllReduce,* | ACK | ctx1, ep5 | — | — |

### 7.4 AllReduce 工作流程

1. CommLib 与 RoCE NIC 行为与 Mode-I/II 一致；

2. 上行数据报文由聚合管道处理：多个入端点、一个出端点；

3. 下行报文由广播管道对称处理：一个入端点、多个出端点；

4. 根节点只有一个管道，连接上行数据报文和下行结果报文：多个入端点、多个出端点——聚合满扇入后直接转为向全部出端点（子方向）广播，无单独的上/下行管道切换；

```c
5. RoCE NIC 观测到丢包时发送 NAK，交换机自 lastAcked+1 起重传。交换机自身观测到丢包（如乱序）时是否主动发送 NAK 为可选——两种选择均正确，但出于性能考虑 SHOULD 主动发送 NAK。
```

### 7.5 Reduce / Broadcast 工作流程

每台交换机各使用一条管道，实现单向数据流（Reduce 用聚合管道，Broadcast 用广播管道）。

### 7.6 组 PSN 同步

```c
聚合树的边允许双向传输；单向操作（Reduce/Broadcast）使同一边上反向流的序列号失同步。Mode-III 的解决方式：当某方向流的 ACK 到达端点时，系统 MUST 同时将该端点上反向流的 PSN 进度（即 ePsn）更新至组进度。
```

### 7.7 拥塞控制的速率同步

Mode-III 中各 rank 窗口独立推进。若各 rank 经历不同拥塞状况，受拥塞者慢、未受拥塞者快；更优选择是由交换机减速较快的 rank，避免过量发送与丢弃（超出管道 PSN 区间）。在首跳交换机上，若报文因超出 PSN 区间被丢弃，交换机 SHOULD 向发送方回复拥塞信号（如 DCQCN 的 CNP）以减速该 rank。

### 7.8 算法（规范性伪代码）

```c
struct Pipe {
    mtu_t  payload[N];      /* 聚合缓冲，SRAM */
    int    degree[N];       /* 扇入计数，SRAM */
    struct EndPoint *fromEps[];   /* 入端点集合（数量 = FAN-IN） */
    struct EndPoint *toEps[];     /* 出端点集合 */
    psn_t  psnStart;              /* 合法 PSN 区间 [psnStart, psnStart+N) */
};
struct EndPoint {
    endpoint_ref_t remote;  /* 对端端点连接信息（IP、QP，见 7.3 节） */
    ip_t ip;  qp_t qp;  port_t port;
    /* 接收状态 */
    bit_t  arrived[N];  psn_t epsn;  struct Pipe *fromPipe;
    /* 发送状态 */
    timer_t resend;  psn_t lastAcked;  psn_t maxPsnSent;  struct Pipe *toPipe;
};
```

```c
while (receive_packet(&pkt)) {
    (ctx, ep, class, fanin, outs) = LookupTable(pkt);
    pkt.idx = pkt.psn % ctx->N;
```

```c
    if (class == ACK) {                               /* —— ACK 路径 —— */
        ReceiveAck(pkt, ep);
        pipe = ep->fromPipe;
        s0 = pipe->psnStart;
        pipe->psnStart = min_over(pipe->toEps, lastAcked) + 1;   /* 滑窗推进 */
        RecycleBuffer(pipe, s0, pipe->psnStart);                 /* 滑窗回收 */
        continue;
    }
                                                      /* —— 数据路径 —— */
    pipe = ep->toPipe;
    toSend = { };
    if (pkt.psn < pipe->psnStart || pkt.psn >= pipe->psnStart + N) {
        continue;                                     /* 越界丢弃（可选回 NAK，7.4 节） */
    }
    isDup = CheckDuplicate(pkt, ep);                  /* 同 6.6 节 */
    while (ep->arrived[ep->epsn % N] == 1) {
        ep->epsn++;                                   /* 推进连续接收点 */
    }
    toSend.add(SendAck(pkt, ep));                     /* 立即逐跳应答 */
    if (!isDup) {
        AggregateData(pipe, pkt);                     /* 同 6.6 节 */
        if (pipe->degree[pkt.idx] == fanin) {
            pkt.payload = pipe->payload[pkt.idx];
            for (out in outs) {
                pkt1 = TranslateHeader(pkt, out);
                out->maxPsnSent = max(out->maxPsnSent, pkt1.psn);
                toSend.add(pkt1, out->port);
                out->resend.set(TIMEOUT);             /* 逐跳重传计时 */
            }
        }
    }
    for ((pkt1, port) in toSend) {
        Forward(pkt1, port);
    }
}
```

```c
void ReceiveAck(pkt, ep) {
    ep->lastAcked = max(ep->lastAcked, pkt.psn);
    ep->resend.set(ep->maxPsnSent > ep->lastAcked ? TIMEOUT : 0);
}
```

```c
packet_t SendAck(pkt, ep) {                /* epsn-1 == pkt.psn 回 ACK，否则回 NAK */
    return MakePacket(ep->ip, ep->remote.ip, ep->remote.qp, ep->epsn - 1,
                      (ep->epsn - 1 == pkt.psn) ? ACK : NAK);
}
```

```c
void Retransmission(timer, ep, ctx) {      /* 超时触发（出端点） */
    for (psn_t idx = ep->lastAcked + 1; idx <= ep->maxPsnSent; idx++) {
        if (ep->fromPipe->degree[idx % ctx->N] != fanin) {
            continue;                       /* 仅重发已聚合满者 */
        }
        Forward(MakePacket(ep->ip, ep->remote.ip, ep->remote.qp, idx,
                           ep->fromPipe->payload[idx % ctx->N]));
        timer.set(TIMEOUT);
    }
}
Mode-III 的重传机制选择不受限：GBN 与 SR 在交换机节点上均可正确工作，Retransmission 模块按所选机制适配报文发送。
```

### 7.9 参数设置

逐跳可靠使缓冲仅须覆盖单跳 BDP：

```c
W = 2 × L × B            （单跳窗口，与树深无关）
N ≥ 2 × W
空间开销：聚合与广播合计 4BL；若支持可复现规约，增至 (D+1)×2BL。
```

## 8 派生原语

```c
Barrier = 空载荷（Operator=BARRIER）AllReduce，利用规约树的同步性质；
```

- ReduceScatter = 多个 Reduce 顺序执行（每段不同 root）；

- AllGather = 多个 Broadcast 顺序执行。

```c
派生原语由控制平面在组初始化时映射为对应基础原语的流量模式（4.2 节的 2N+1 规则预配置）。
```

## 9 正确性与模式分析

三种模式在正确性、传输效率、逻辑简单性、空间简单性、丢包容忍五个维度各有优势；实现方可按硬件能力与场景取舍。

五个维度的总体对比见下表（★ 越多越好；逐项论证见 9.1–9.5 各条）：

| 属性 | Mode-I | Mode-II | Mode-III |
| --- | --- | --- | --- |
| 正确性（Correctness） | ★★★ | ★★★ | ★★★ |
| 传输效率（Transmission Efficiency） | ★★⯪ | ★★★ | ★★★ |
| 逻辑简单性（Logic Simplicity） | ★☆☆ | ★★★ | ★★☆ |
| 空间简单性（Space Simplicity） | ★★⯪ | ★☆☆ | ★★★ |
| 丢包容忍（Loss Tolerance） | ★★★ | ★☆☆ | ★★★ |

9.3“逻辑复杂度”与 9.4“空间开销”为逆向表述——复杂度/开销越低，本表★越多。

### 9.1 正确性

协议正确性立足两大支柱：与单节点计算的等价性（每个结果依赖的数据元素不缺失、不重复、不错对象）与协议终止性。

- Mode-I：正确性继承自底层 RoCE 传输层——IncEngine 只处理有序、唯一、有效的报文，按 PSN 顺序索引数据元素即可保证聚合准确。

```c
Mode-II：端侧重传保证数据完整；CheckDuplicate 防止重复计算；寻址冲突由 aggregate-then-forward 机制消解——该机制约束最快与最慢 rank 之间的偏差，保证在途报文 PSN 范围不超过窗口的两倍（2W）；将交换机缓冲取为 2W 即防止报文碰撞与错误映射。
Mode-III：同样依靠逐跳重传与冗余检测；每个计算缓冲维护恰与其容量（N）相同的合法 PSN 区间，防止 PSN 差大于 N 的报文别名到同一内存位置。
```

所有模式均以超时重传为保底机制，保证协议在丢包及重传条件下最终终止。

### 9.2 传输效率

```c
交换机均为存储转发模型，但粒度不同：Mode-I 为消息粒度（M 个 MTU，须收齐整条消息才处理），Mode-II/III 为包（MTU）粒度流水线。
```

```mermaid
gantt
 title 传输效率对比（存储转发粒度）
 dateFormat X
 axisFormat %s
 section 包交换 Mode-II/III
 hop1（U/B） :p1, 0, 1
 hop2（U/B） :p2, 1, 1
 hop3（U/B） :p3, 2, 1
 section 消息交换 Mode-I
 hop1（M·U/B） :m1, 0, 4
 hop2（M·U/B） :m2, 4, 4
 hop3（M·U/B） :m3, 8, 4
```

```c
  (a) 包交换（Mode-II/III）：存储转发粒度 = 一个报文（U 字节）
  (b) 消息交换（Mode-I）：存储转发粒度 = 一条消息（M×U 字节）
```

图 11　传输效率对比（存储转发粒度）

```c
设 AllReduce 在深度 H 的聚合树上执行，两叶节点间路径含 2H-2 条边、途经 2H-3 台中间交换机，应用数据总量 S 字节。总时间由传播时延与传输时延组成：
T(Mode-I)      = (2H-2)·L + (2H-3)·M·U/B + S/B
T(Mode-II/III) = (2H-2)·L + (2H-3)·U/B   + S/B
Mode-II/III 相对 Mode-I 减少传输时间 (2H-3)(M-1)·U/B。实践中若 S ≫ M·U（超大消息）或 L ≫ S/B（极小消息），此优势不显著。
```

### 9.3 逻辑复杂度

按实现模块数与代码行数比较，从简单到复杂依次为：Mode-II < Mode-III < Mode-I。

### 9.4 空间开销

| 模式 | 流控范围 | 基本开销 | 可复现规约开销 |
| --- | --- | --- | --- |
| Mode-I | 逐跳 | ≈(D+1)×2BL | （天然可复现） |
| Mode-II | 端到端 | 4(H-1)BL | 4(H-1)(D+1)BL |
| Mode-III | 逐跳 | 4BL | (D+1)×2BL |

空间开销从小到大：Mode-III = Mode-I < Mode-II。Mode-I 强制可复现；Mode-III 提供非可复现选项，可达到最小空间。

### 9.5 丢包容忍

```c
设 r 为报文传输成功率（1-r 为丢包率），F(r) 为吞吐衰减因子；深度 H 的聚合树上 AllReduce 数据报文途经 2H-2 跳（第 i 跳向第 i+1 跳：1≤i≤H-1 为上行，H≤i≤2H-2 为下行）。
Mode-I/III（逐跳独立重传）：兄弟节点间传输相互独立，父节点吞吐由最慢子节点同步——逐跳按 min 衰减：
```

T_i = B                                    (i = 1)

T_i = T_{i-1} · min_{j∈children(i)} F(r_j) (上行段)

T_i = T_{i-1} · min_{j∈siblings(i)} F(r_j) (下行段)

```c
Mode-II（端到端）：聚合中同一 PSN 全部报文的成功被强制与最慢者同步；广播中受丢包影响的 rank 须分带宽重传，同时因同步性拖慢无损 rank——按乘性模型衰减（min 换为 ∏）。
取 r_j = r、F(r) = r 简化（实际系统中 F(r) 可能劣于线性，因丢包触发拥塞控制降低发送速率/窗口）：
Mode-I / Mode-III:  T ≈ B · r^(2(H-1))
Mode-II:            T ≈ B · r^(2(H-1)(D-1))     （乘性退化）
Mode-I/III 丢包容忍优于 Mode-II。实践中若部署无损二层（PFC/CBFC，r ≈ 1），三模式表现相近。
```

## 10 回退与系统容错

运行 ETH+ 的分布式系统需处理运行时交换机、链路、rank 故障：

- 网络切片与 故障转移：ETH+ 可作为网络切片运行（CommLib/IncEngine 实例与传统 CCL/交换机转发分离），并以传统 CCL（如 NCCL）为回退（fallback）；切换过程可经 MCCS (SIGCOMM'24) 类服务启用。

- 组级故障：ETH+ 自身以重初始化通信组处理故障（对齐 UEC 规范更新的做法）。控制平面在 all-or-nothing 资源锁定失败时触发回退（见《控制平面-集群》）。

- 运行时成员故障和替换：需要 rank 沙箱化与运行时组成员变更，可应用 TrainMover (OSDI'26) 类机制。

- INC 不可用回退：资源不足、聚合树不完整或不可恢复故障时，回退至主机侧集合通信。

## 11 安全与多租户隔离

- 空间隔离：不同通信组的槽位/上下文物理隔离（静态划分 SRAM，类 SwitchML/NetReduce 单层方案，ETH+ 扩展到多层 Clos）。同一物理端口在 EDT 模式下一般只服务一个组。

- 时间隔离：时间复用时按调度错峰（交换机内存按集合通信调用时分复用，见 6.5 节），或经 FCFS 锁 + all-or-nothing 释放避免半占用（见《控制平面-集群》）。

- 数据面校验：以 ICRC/校验和丢弃损坏报文；PSN 区间检测拒绝乱序/越界分组，防跨组数据污染。

```c
租户标识：组由 tenant_id + job_id 标识，IncEngine MUST NOT 跨组复用未释放的聚合槽（由控制平面保证，数据面以上下文隔离强制）。
```

- 数据通道安全沿用 RoCE 既有机制；控制信道安全见《控制平面-集群》。

## 12 与其他两份规范的接口

| 接口对端 | 内容 | 方向 |
| --- | --- | --- |
| 《控制平面-集群》（IncManager） | 组初始化时下发聚合树、上下文、端点、管道、各连接表/路由表表项、聚合缓冲地址；teardown 时删除 | 控制器 → IncEngine（经 IncAgent） |
| 《控制平面-集群》 | 数据面异常上报：GROUP_TIMEOUT（重传超阈）、CONTEXT_FAULT（缓冲损坏）、计数快照 | IncEngine → 控制器 |
| 《控制平面-交换机》（SONiC/SAI 风格） | 本规范定义的聚合器/算子流水线/查询表/管道在单台交换机上的配置对象模型与下发；本规范定义其协议语义，《控制平面-交换机》定义其配置 API | 配置面 ↔ IncEngine |
| RoCE / IBTA | 数据通道承载于标准 RoCEv2（Annex A17）；本规范仅约定 INC 对 BTH/ImmDt 字段的使用，不改 RoCE 线格式 | 数据面 |

## 13 参考文献

1. EPIC: Abstraction and Polymorphism of In-Network Collectives on Ethernet（ACM SIGCOMM'26）

2. SwitchML: Scaling Distributed Machine Learning with In-Network Aggregation (NSDI'21)

3. ATP: In-network Aggregation for Multi-tenant Learning (NSDI'21)

4. Shuo Liu, Qiaoling Wang, Junyi Zhang, Wenfei Wu, Qinliang Lin, Yao Liu, Meng Xu, Marco Canini, Ray C. C. Cheung, Jianfei He. In-Network Aggregation with Transport Transparency for Distributed Training. ASPLOS 2023, Vol. 3, pp. 376–391. DOI: 10.1145/3582016.3582037.

5. SHARP: Scalable Hierarchical Aggregation and Reduction Protocol (ISC HPC 2020)

6. PANAMA: In-network Aggregation for Shared ML Clusters (MLSys'21)

7. Ultra Ethernet Consortium Specification 1.0 (2025) — INC / UET 章节

8. IBTA RoCEv2 (InfiniBand Architecture Specification Annex A17)

9. Yongji Wu, Yechen Xu, Jingrong Chen, Zhaodong Wang, Ying Zhang, Matthew Lentz, Danyang Zhuo. MCCS: A Service-based Approach to Collective Communication for Multi-Tenant Cloud. ACM SIGCOMM 2024, pp. 679–690. DOI: 10.1145/3651890.3672252. —— 通信库切片参考

10. TrainMover: An Interruption-Resilient Runtime for ML Training（OSDI'26）—— 系统容错参考。https://www.usenix.org/conference/osdi26/presentation/lao
