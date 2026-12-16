# 第 3 册　控制平面－交换机

> 高通量以太网协议（1.2）  
> ETH+ In-Network Collective (1.2)  
> 在网计算　第 3 册　控制平面－交换机  
> 2026年10月18日  
> Copyright © 2026 ETH+ Consortium. All rights reserved.

## 1 范围与术语

### 1.1 范围

本册规定在网计算（INC）系统的单交换机控制平面，涵盖交换机侧代理 IncAgent 的模块组成、模块间交互和本机状态存储，以及交换机启动、通信组建立与销毁、配置一致性检查的工作流程。

三册分工：

| 册 | 规定内容 | 不规定 |
| --- | --- | --- |
| 第 1 册《概况和数据平面》 | 报文格式、三种模式的转发与聚合语义、查询表 / 上下文 / 资源块的抽象语义 | 抽象对象的配置方法 |
| 第 2 册《控制平面-集群》 | 抽象对象的配置责任方、协议及顺序；控制器 IncManager 的内部子系统 | 抽象对象在单台交换机上的实现 |
| 本册《控制平面-交换机》 | 单台交换机处理 IncManager 配置的模块、状态表示及芯片配置过程；本机能力与故障上报机制 | 集群级放置与分配；芯片内部实现 |

本册沿用《控制平面-集群》第 2.2 节对状态读写和消息通知的定义，以及第 2.3.3 节的配置状态数据结构。交换机侧按模块分层，使用 Redis 存储状态并通过其发布订阅机制传递消息。状态存储沿用 SONiC 的 STATE_DB、APPL_DB 和 ASIC_DB 三个数据库及其分工。本机实现沿用上述数据库，不新增数据库。

本册不涉及：数据面报文语义、芯片内部实现、SAI 之外的厂商 SDK 细节、具体编程语言绑定。

本册导读　整体结构　·　OpenINC 客户端　·　IncOrch　·　AsicSync　·　实现参考

### 1.2 术语

| 术语 | 含义 |
| --- | --- |
| IncAgent | 交换机侧控制代理，本册的对象；由 OpenINC 客户端、IncOrch、AsicSync 三个模块与一个状态事件总线构成（2.1 节） |
| OpenINC 客户端 | IncAgent 的北向模块：与 IncManager 的 OpenINC 服务器建连、收发 OpenINC 协议消息、收发 LLDP；把下发的配置写入APPL_DB |
| IncOrch | IncAgent 的中间模块：把APPL_DB 的配置状态翻译、拆解为 ASIC_DB 的芯片相关小表；编排安装 / 删除顺序；把芯片物理状态中继到 STATE_DB |
| AsicSync | IncAgent 的南向模块：唯一直接操作芯片（经 SAI / 厂商 SDK）的模块；查询能力、安装 / 删除 / 读回配置、探测端口、上报故障 |
| 状态事件总线 | 本机的 Redis：既是三个数据库的宿主，也是三个模块之间瞬时消息的发布订阅总线。集成 SONiC 的设计，操作接口与语义按 Redis 假设（2.1 节注） |
| STATE_DB / APPL_DB / ASIC_DB | SONiC 既有的三个 Redis 逻辑库（编号 6 / 0 / 1），本册分别用于物理状态（面向上层）、配置状态（集群语义）、芯片相关的物理与配置状态（2.2 节） |
| 物理状态 / 配置状态 | 与《控制平面-集群》2.3.1 节同义：前者是交换机与芯片的实际状态（能力、端口），后者是 IncManager 指定的目标配置 |
| IncEngine | 交换机数据平面的在网计算处理单元（芯片），见《概况和数据平面》 |
| 消息类型 | 三个模块之间总线消息的类型，按"工作流程前缀 + 语义名"命名（BOOT_CapQuery、GRP_ApplWritten …），目录见 2.4 节 |
| RuleBatch | 《控制平面-集群》7.1.3 节定义的下发单元：一个节点上、一个类别（RB / CTX / EP / TBL）的一批配置对象；本册的通信组流程以它为输入 |

## 2 整体结构

### 2.1 体系结构

IncAgent 由三个上下堆叠的模块和一个状态事件总线构成：最顶层的 OpenINC 客户端北向接 IncManager 的 OpenINC 服务器，最底层的 AsicSync 南向接芯片，IncOrch 居中；三个模块都不直接调用彼此，一律经右侧的状态事件总线（Redis）读写状态、发布和订阅消息。

```mermaid
flowchart TB
    M[IncManager<br/>OpenINC server]
    subgraph A[IncAgent]
      C[OpenINC Client<br/>session, codec, LLDP tx/rx]
      O[IncOrch<br/>translate, decompose, orchestrate<br/>relay physical state]
      S[AsicSync<br/>SAI / SDK driver, probe, readback]
      subgraph R[State & Event Bus — Redis]
        ST[(STATE_DB<br/>physical: caps, ports, oper)]
        AP[(APPL_DB<br/>config: context, endpoint,<br/>rule, rb, pipe, port ip)]
        AS[(ASIC_DB<br/>physical copy and config small tables)]
      end
    end
    E[IncEngine<br/>ASIC, data plane]
    M <-->|OpenINC RPC over TLS| C
    C -->|write APPL| AP
    C -->|read STATE| ST
    C <-.->|Pub/Sub| R
    O -->|read APPL / ASIC| AP
    O -->|write STATE| ST
    O -->|write ASIC| AS
    O <-.->|Pub/Sub| R
    S -->|read / write ASIC| AS
    S <-.->|Pub/Sub| R
    S <-->|SAI / vendor SDK| E
```

```text
  (1) OpenINC 客户端：北向接 IncManager 的 OpenINC 服务器；读 STATE_DB 上报能力，
      把下发配置写 APPL_DB（第 3 节）
  (2) IncOrch：读 APPL_DB 翻译、拆解后写 ASIC_DB；读 ASIC_DB 的物理状态写 STATE_DB；
      编排顺序与回滚（第 4 节）
  (3) AsicSync：唯一直接操作芯片的模块；查能力、装 / 删 / 读回配置、探测端口，
      结果写回 ASIC_DB（第 5 节）
  (4) 状态事件总线：本机 Redis，宿主 STATE_DB / APPL_DB / ASIC_DB 三个逻辑库（2.2 节），
      同时是三个模块之间瞬时消息的发布 / 订阅总线（2.4 节、6.1 节）
  read / write = 状态读取 / 写入；pub / sub = 消息发布 / 订阅（规范性定义见本节"模块交互方式"）
  OpenINC 客户端与 AsicSync 互不订阅对方的消息，一律经 IncOrch 中转
```

图 1　IncAgent 的三个模块与状态事件总线

注：状态事件总线集成 SONiC 的设计——三个数据库即 SONiC 的 STATE_DB / APPL_DB / ASIC_DB，消息总线即同一 Redis 实例的 Pub/Sub。本册对总线的操作接口与语义一律按 Redis 假设（Hash 表、| / : 分隔的键、keyspace 通知、PUBLISH / SUBSCRIBE），实现时可直接用 SONiC 的 swsscommon（Table、SubscriberStateTable、NotificationProducer / NotificationConsumer），也可用任何等价的 Redis 客户端。

| 模块 | 职责 | 读的库 | 写的库 | 详见 |
| --- | --- | --- | --- | --- |
| OpenINC 客户端 | 与 IncManager 建连、保活、编解码；应 IncManager 请求上报能力与拓扑；把下发的RuleBatch 写成配置状态；收发 LLDP；上报异步事件 | STATE_DB | APPL_DB（意图字段） | 第 3 节 |
| IncOrch | 把APPL_DB 的集群语义配置翻译、拆解为 ASIC_DB 的芯片相关小表；校验依赖与顺序；回滚；把 ASIC_DB 里的物理状态中继到 STATE_DB | APPL_DB、ASIC_DB | STATE_DB、ASIC_DB（意图字段）、APPL_DB（oper 字段） | 第 4 节 |
| AsicSync | 查询芯片能力与端口；按ASIC_DB 的小表安装 / 删除芯片配置；读回芯片配置；探测端口活性；捕获芯片故障 | ASIC_DB | ASIC_DB（物理状态、oper 字段、sai_oid） | 第 5 节 |
| 状态事件总线 | 三个库的宿主 + 消息总线；不含业务逻辑 | — | — | 2.2、6.1 节 |

模块交互遵循《控制平面-集群》第 2.2 节的两项规范性定义。在交换机侧，由本机 Redis 承担状态事件子系统的相应职责。

- 定义一：状态写入 / 读取。"写入 X" / "读取 X"（X ∈ {STATE_DB, APPL_DB, ASIC_DB}）指某模块向本机 Redis 的对应逻辑库写入或读取一条或一批表项。与集群侧不同，本机的写入以 Redis 的 Hash 操作为单位（HSET / DEL，多表项用 MULTI / EXEC 成批），不提供跨表事务；一致性由 2.2.1 节的单一写者规则和 4.3 节的顺序校验保证。

- 定义二：消息通知。"模块 A 通过 X 类型消息通知模块 B" 指：A 向本机 Redis 发布（PUBLISH）类型为 X 的消息并附上消息上下文；B 订阅（SUBSCRIBE）类型 X 从而获得该消息及其上下文。通道名 = inc: + 消息类型小写（6.1 节）。消息类型按"工作流程前缀 + 语义名"命名：BOOT_（交换机初始化，2.3.1 节）、GRP_（通信组初始化，2.3.3 节）、DEL_（通信组销毁，2.3.4 节）、CHK_（一致性检查，2.3.5 节）、EVT_（运行时事件与故障上报）。全部消息类型见 2.4 节。

两条约束与集群侧相同：

1. 三个模块之间 MUST NOT 直接调用（不共享内存、不开旁路 socket）；所有交互只有上述两种方式；

2. 状态写入本身不产生消息。写入方若要让下一个模块处理，MUST 显式发布消息，上下文携带足以定位表项的键（gid、category、键列表）；接收方据键读取状态。

模块之间的交互一览：

| 交互 | 方式 | 内容 | 定义于 |
| --- | --- | --- | --- |
| OpenINC 客户端 → IncOrch | 消息 | GRP_ApplWritten、DEL_ApplDeleted、CHK_Request | 2.3.3–2.3.5、2.4 |
| IncOrch → OpenINC 客户端 | 消息 | BOOT_Ready、GRP_Done、DEL_Done、CHK_Reply、EVT_PortStatus、EVT_Async | 2.3、2.4 |
| IncOrch → AsicSync | 消息 | BOOT_CapQuery、EVT_PortProbe、GRP_AsicWritten、DEL_AsicDeleted、CHK_AsicRead | 2.3、2.4 |
| AsicSync → IncOrch | 消息 | BOOT_CapReply、EVT_PortChanged、EVT_AsicFault、GRP_AsicDone、DEL_AsicDone、CHK_AsicReply | 2.3、2.4 |
| OpenINC 客户端 ↔ Redis | 状态读写 | 读STATE_DB；写 APPL_DB 意图字段 | 2.2、第 3 节 |
| IncOrch ↔ Redis | 状态读写 | 读APPL_DB、ASIC_DB；写 ASIC_DB 意图字段、STATE_DB、APPL_DB oper 字段 | 2.2、第 4 节 |
| AsicSync ↔ Redis | 状态读写 | 读ASIC_DB 意图字段；写 ASIC_DB 物理状态与 oper 字段 | 2.2、第 5 节 |
| OpenINC 客户端 ↔ IncManager | OpenINC 协议（RPC over TLS） | Hello / Echo / CapabilityRequest / EmitLldp / ApplyRules / ReadState / AsyncEvent，见《控制平面-集群》3.3、7.1 节 | 第 3 节 |
| AsicSync ↔ 芯片 | SAI / 厂商 SDK | 能力查询、对象创建 / 删除 / 读取、端口状态、故障回调（本册以假设的接口集描述，第 5 节） | 第 5 节 |

OpenINC 客户端与 AsicSync 互不订阅对方的消息，一律经 IncOrch 中转 —— 与集群侧"OpenINC 子系统与用户策略子系统经网络管理子系统中转"同构。

### 2.2 系统状态

#### 2.2.1 两类状态与三个库

本机状态只分两类：物理状态（交换机与芯片客观有什么）与配置状态（IncManager 打算配成什么）。物理状态自底向上产生：AsicSync 从芯片取得后写入 ASIC_DB，IncOrch 读出后写入 STATE_DB，OpenINC 客户端应 IncManager 请求读取 STATE_DB 上报。配置状态自顶向下流动：OpenINC 客户端把 IncManager 下发的内容写入 APPL_DB 并通知 IncOrch，IncOrch 翻译、拆解后写入 ASIC_DB 并通知 AsicSync，AsicSync 据此配置芯片。

| 状态 | 库 | 写者（字段） | 读者 | 键格式（SONiC 约定） | 内容 |
| --- | --- | --- | --- | --- | --- |
| 物理状态 | ASIC_DB | AsicSync | IncOrch | ASIC_STATE:INC_SWITCH_CAPABILITY、ASIC_STATE:INC_PORT:&lt;port_id&gt; | 芯片能力、端口列表与端口运行状态（源，2.2.4 节） |
| 物理状态 | STATE_DB | IncOrch | OpenINC 客户端 | INC_SWITCH_CAPABILITY\|switch、INC_PORT\|&lt;port_id&gt; | 同上（面向上层的副本，2.2.3 节） |
| 配置状态 | APPL_DB | OpenINC 客户端（意图字段）；IncOrch（oper_status / reason） | IncOrch | INC_CONTEXT:&lt;gid&gt;、INC_LOOKUP_RULE:&lt;gid&gt;:&lt;rule_id&gt; … | 《控制平面-集群》2.3.3 节的配置对象，限本机（2.2.2 节） |
| 配置状态 | ASIC_DB | IncOrch（意图字段）；AsicSync（oper_status / sai_oid） | AsicSync | ASIC_STATE:INC_FLOW_MATCH:&lt;rule_id&gt; … | 按关系型分解后的芯片相关小表（2.2.4 节） |

写者规则 MUST 遵守：每个表项的意图字段只有一个写者，oper 字段只有一个写者，且二者不同；STATE_DB 只有 IncOrch 写；OpenINC 客户端不碰 ASIC_DB，AsicSync 不碰 APPL_DB 与 STATE_DB。这与 SONiC "配置意图与运行事实分库、分写者"的原则一致。

三个库的键分隔符沿用 SONiC：STATE_DB 用 |，APPL_DB 与 ASIC_DB 用 :，ASIC_DB 的键另带 ASIC_STATE: 前缀。

#### 2.2.2 APPL_DB：配置状态（复用《控制平面-集群》2.3.3 节）

APPL_DB 保存的就是《控制平面-集群》2.3.3 节定义的配置状态对象，字段定义不做任何改动，只做三件事：限定为本机（node_id = 本机）、把对象键改写成 SONiC 的 表名:主键 形式、增加两个由 IncOrch 回填的 oper 字段。对象来源是 IncManager 经 CRT_SwitchCfg 消息、由 OpenINC 服务器以 ApplyRules(RuleBatch) 下发的四个类别：

| RuleBatch 类别 | 承载的对象（集群册 7.1.3 节） | APPL_DB 表项 | 字段 = 集群册对象的字段 | 增加的 oper 字段 |
| --- | --- | --- | --- | --- |
| RB | RbAlloc / RbFree | INC_RB:&lt;gid&gt; | SramRange：rb_id、offset_bytes、length_bytes、layout[]、oversubscribed | oper_status、reason |
| CTX | ContextMod | INC_CONTEXT:&lt;gid&gt; | TreeNode + IncTree 的数据面参数：tree_node_id、is_root、mode、primitive、data_type、reduce_op、fanin、array_n、window_w、reproducible、rb_id | 同上 |
| EP | EndpointConfig | INC_ENDPOINT:&lt;gid&gt;:&lt;ep_id&gt; | Endpoint：tree_node_id、port_id、qp、psn_init、rank_id、send_state、recv_state | 同上 |
| EP | PipeConfig（仅 Mode-III） | INC_PIPE:&lt;gid&gt;:&lt;pipe_id&gt; | 管道：from_eps[]、to_eps[]、fanin、psn_start、slot_count、window | 同上 |
| TBL | TableEntryMod | INC_LOOKUP_RULE:&lt;gid&gt;:&lt;rule_id&gt; | LookupRule：match_tuple、match_opcode、invocation、class、ctx、ep、fanin、outs[] | 同上 |

此外有一张本机配置表，不来自 IncManager，由 OpenINC 客户端在开机时按本地配置文件写入（2.3.1 节）：

| APPL_DB 表项 | 字段 | 含义 |
| --- | --- | --- |
| INC_PORT_IP:&lt;port_id&gt; | ip、prefix_len、mac | 端点<IP, QP> 里 IP 的来源；能力上报时随 NodePort.ip 报给 IncManager（集群册 2.3.2 节） |

oper_status 取 PENDING（已写入、未安装）/ INSTALLED / FAILED；reason 在 FAILED 时携带错误码（集群册 7.1.3 节 RuleBatchAck 的错误码集合）。IncManager 侧对应的是同一对象的 oper 回填字段（集群册 4.2.1 节）。

#### 2.2.3 STATE_DB：物理状态

STATE_DB 只保存交换机与芯片的物理状态，即 IncManager 在能力上报时要拿走的东西，字段与《控制平面-集群》2.3.2 节的 PhysicalNode / NodePort 及 7.1.3 节的 CapabilityReply 逐项对应：

| STATE_DB 表项 | 字段 | 写者 | 更新时机 |
| --- | --- | --- | --- |
| INC_SWITCH_CAPABILITY\|switch | supported_modes、supported_primitives、supported_data_types、supported_reduce_ops、reproducible_capable、sram_total_bytes、sram_min_rb_bytes、sram_alignment、max_groups、max_endpoints、max_pipes、payload_mtu_max、generation | IncOrch | 开机能力查询后（2.3.1 节）；能力变化时 |
| INC_PORT\|&lt;port_id&gt; | mac、ip（来自 INC_PORT_IP）、speed_bps、oper_state（UP / DOWN）、last_change_ts | IncOrch | 开机后；EVT_PortChanged 时（2.3.1 节第 5 步） |

STATE_DB 里不放配置状态、安装回执或计数：安装回执走消息与 APPL_DB 的 oper 字段，计数走 COUNTERS_DB（本册不展开）。

#### 2.2.4 ASIC_DB：物理状态与拆解后的配置状态

ASIC_DB 是 IncOrch 与 AsicSync 之间的契约，内容与芯片相关。本册给出的表结构是一个案例：物理状态部分与 STATE_DB 相同；配置状态部分把《概况和数据平面》3.2 节"一次查表返回 (ctx, ep, class, fanin, outs)"的大查询表，按关系型数据库的分解方法拆成若干小表，使表项规模最小、可共享的行只存一份。

注：ASIC_DB 的数据结构是与 ASIC 相关的，不同芯片可以不同。本册给出的 ASIC_DB 表结构，是一种依赖关系型数据库表项分解、以极小化表项规模为目标的设计：把大查询表中重复出现的"调用""类别 / 动作链""出端点集合""上下文""管道"各自归一成独立小表，大表只剩"匹配 → 绑定"两跳。实现方 MAY 按自家芯片的表结构替换本节，但 MUST 保持 2.2.2 节 APPL_DB 不变——芯片差异被 IncOrch 的翻译吸收（第 4 节）。

物理状态（AsicSync 写，IncOrch 读）：

| ASIC_DB 表项 | 字段 | 说明 |
| --- | --- | --- |
| ASIC_STATE:INC_SWITCH_CAPABILITY | 与STATE_DB 的 INC_SWITCH_CAPABILITY\|switch 相同 | AsicSync 从芯片查得的原始值 |
| ASIC_STATE:INC_PORT:&lt;port_id&gt; | mac、speed_bps、lanes、oper_state、sai_oid | 端口物理状态与 SAI 端口对象句柄 |

配置状态（IncOrch 写意图字段，AsicSync 写 oper_status / sai_oid）。左列是 APPL_DB 的来源对象，右列是拆解结果：

| 来源（APPL_DB） | ASIC_DB 表项 | 意图字段 | 说明 |
| --- | --- | --- | --- |
| INC_RB:&lt;gid&gt; | ASIC_STATE:INC_RB:&lt;rb_id&gt; | offset_bytes、length_bytes、layout[] | 资源块，一比一 |
| INC_CONTEXT:&lt;gid&gt; | ASIC_STATE:INC_CONTEXT:&lt;context_id&gt; | mode、fanin、is_root、rb_payload、rb_degree、rb_arrived、array_n、window_w、reproducible | 上下文；三个rb_* 是指向 INC_RB 的间接层指针（集群册 3.1.1 节） |
| INC_ENDPOINT:&lt;gid&gt;:&lt;ep_id&gt; + INC_PORT_IP | ASIC_STATE:INC_ENDPOINT:&lt;context_id&gt;:&lt;endpoint_id&gt; | local_ip、local_qp、egress_port、psn_init、to_pipe、from_pipe | 端点；local_ip 由 INC_PORT_IP 连接得到，to/from_pipe 仅 Mode-III |
| INC_PIPE:&lt;gid&gt;:&lt;pipe_id&gt; | ASIC_STATE:INC_PIPE:&lt;context_id&gt;:&lt;pipe_id&gt; | direction、fanin、psn_start、slot_count、window、from_eps[]、to_eps[] | 管道，仅 Mode-III |
| INC_LOOKUP_RULE.{match_tuple, match_opcode, invocation, outs} | ASIC_STATE:INC_FLOW_MATCH:&lt;rule_id&gt; | sip、dip、dest_qp、opcode、priority、call_profile_id、replication_group_id、binding_id | 大表第一跳：头部匹配 → 调用、出端点集合、绑定号；出端点集合依据调用配置 |
| INC_LOOKUP_RULE.{ctx, ep, class} | ASIC_STATE:INC_FLOW_BINDING:&lt;binding_id&gt; | context_id、endpoint_id、class_profile_id、pipe_id、ref_count | 大表第二跳：绑定号 → 与调用无关的四个外键，共享行：同一端点、同一类别的各调用共用 |
| INC_LOOKUP_RULE.invocation | ASIC_STATE:INC_CALL_PROFILE:&lt;call_profile_id&gt; | primitive、operator、data_type、ref_count | 调用，共享行：同一 (原语, 算子, 类型) 只存一份 |
| INC_LOOKUP_RULE.class + INC_CONTEXT.mode | ASIC_STATE:INC_CLASS_PROFILE:&lt;class_profile_id&gt; | class、action_chain[]、ack_policy、ref_count | 类别 → 数据面模块动作链，共享行，按模式预置（4.2 节） |
| INC_LOOKUP_RULE.outs[] | ASIC_STATE:INC_REPLICATION_GROUP:&lt;replication_group_id&gt; | members[]、ref_count | 出端点集合，共享行：相同成员集只存一份；由匹配行按调用引用 |
| （IncOrch 内部） | ASIC_STATE:INC_MAP:&lt;appl_key&gt; | asic_keys[] | 正向映射：一条APPL_DB 表项拆成了哪些 ASIC_DB 行，供删除时反推（4.4 节） |

每条配置表项另有 AsicSync 回填的 oper_status（PENDING / INSTALLED / FAILED）与 sai_oid（芯片对象句柄，只有 AsicSync 解释）。

调用与出端点集合放在匹配行而不是绑定行，因为同一端点上同一类报文在不同调用下的出端点集合不同（AllReduce 上行送父端点，Broadcast 只向子端点复制），而 IncManager 为每个调用预装一行匹配（流量模式与规则预装见《概况和数据平面》第 4.2 节，单原语组方案见第 6.5 节）——所以 replication_group_id 依据 call_profile_id 配置；与调用无关的上下文 / 端点 / 类别 / 管道归入绑定行，被同一端点的各调用共享。分解后，数据面一次查表在控制面视角变成两跳：

```mermaid
flowchart LR
    P[pkt] --> FM[INC_FLOW_MATCH<br/>sip, dip, dest_qp, opcode]
    FM --> CP[INC_CALL_PROFILE<br/>primitive, operator, type]
    FM --> RG[INC_REPLICATION_GROUP<br/>members]
    FM --> FB[INC_FLOW_BINDING<br/>context_id, endpoint_id,<br/>class_profile_id, pipe_id]
    FB --> CTX[INC_CONTEXT<br/>fanin, rb_*]
    FB --> EP[INC_ENDPOINT<br/>local IP/QP, egress]
    FB --> CL[INC_CLASS_PROFILE<br/>class, action_chain]
```

这只是控制面的存储形态；AsicSync 把它们连接、编译成芯片真正的一张或多张 match / action 表（第 5 节），芯片不逐表访问 Redis。

### 2.3 工作流程

五条工作流程包括：交换机初始化（本机自举）、系统初始化（接入集群）、通信组初始化、通信组销毁、一致性检查。时序图约定与《控制平面-集群》相同：read / write 指对本机 Redis 三个库的读取 / 写入；带消息类型的箭头由发布方指向订阅方，经 Redis 转发；图中隐去 Redis 本身。IncManager 与 OpenINC 客户端之间的箭头是 OpenINC 协议消息（集群册 7.1 节），AsicSync 与芯片之间的箭头是 SAI / SDK 调用（第 5 节）。

#### 2.3.1 交换机初始化

1. 启动：三个模块启动，建立状态数据库与事件总线（本机 Redis 就绪、三个逻辑库可用）；OpenINC 客户端按本地配置文件把各端口的 IP 写入 APPL_DB（INC_PORT_IP:&lt;port_id&gt;，2.2.2 节）；

2. 能力查询：IncOrch 通过 BOOT_CapQuery 类型消息通知 AsicSync 查询芯片与设备能力；AsicSync 经 SAI / SDK 取得支持模式、SRAM 总量、端口列表等，写入 ASIC_DB（物理状态，2.2.4 节），通过 BOOT_CapReply 类型消息通知 IncOrch；IncOrch 读取 ASIC_DB，把 INC_PORT_IP 的 IP 合入端口表，写入 STATE_DB（2.2.3 节），再通过 BOOT_Ready 类型消息通知 OpenINC 客户端"本机状态已就绪"；

3. 接入：OpenINC 客户端按配置连接集群控制器 IncManager 的 OpenINC 服务器，发 Hello 完成版本协商（集群册 3.3.1 节）—— 这一步即向 IncManager 通知节点接入，IncManager 侧由此产生 INIT_NodeJoin；

4. 保活：OpenINC 客户端与 IncManager 运行心跳协议（EchoRequest / EchoReply，ECHO_INTERVAL 缺省 1 s）；连续 ECHO_FAIL_MULT 次失败即重连，重连凭 node_uuid 核对身份；

5. 端口活性：IncOrch 每 PORT_PROBE_INTERVAL（缺省 1 s）通过 EVT_PortProbe 类型消息通知 AsicSync 检查端口活性；AsicSync 发现端口状态变化（如 Down）则写入 ASIC_DB（INC_PORT.oper_state）并通过 EVT_PortChanged 类型消息通知 IncOrch；IncOrch 写入 STATE_DB 并通过 EVT_PortStatus 类型消息通知 OpenINC 客户端；OpenINC 客户端向 IncManager 发 AsyncEvent(PORT_STATUS)（IncManager 侧对应 EXPT_PortStatus）。

```mermaid
sequenceDiagram
    participant M as IncManager
    participant C as OpenIncCli
    participant O as IncOrch
    participant S as AsicSync
    participant E as IncEngine
    C->>C: load config, write APPL_DB (port IP)
    O->>S: BOOT_CapQuery
    S->>E: SAI get caps / ports
    E-->>S: caps, ports
    S->>S: write ASIC_DB physical state
    S-->>O: BOOT_CapReply
    O->>O: read ASIC_DB, write STATE_DB
    O-->>C: BOOT_Ready
    C->>M: Hello
    M-->>C: HelloReply
    loop every ECHO_INTERVAL
      C->>M: EchoRequest
      M-->>C: EchoReply
    end
    loop every PORT_PROBE_INTERVAL
      O->>S: EVT_PortProbe
      S->>E: SAI get port oper
      E-->>S: oper status
      S->>S: write ASIC_DB port state
      S-->>O: EVT_PortChanged
      O->>O: write STATE_DB port state
      O-->>C: EVT_PortStatus
      C-->>M: AsyncEvent(PORT_STATUS)
    end
```

```text
  (1) 三个模块启动；OpenINC 客户端按本地配置文件写入 APPL_DB 的 INC_PORT_IP
  (2) IncOrch 以 BOOT_CapQuery 请求能力；AsicSync 经 SAI / SDK 查得后写入 ASIC_DB 的物理状态
  (3) IncOrch 读取 ASIC_DB 物理状态，合入端口 IP 后写入 STATE_DB，以 BOOT_Ready 通知 OpenINC 客户端
  (4) OpenINC 客户端连接 IncManager 并完成 Hello 版本协商，即"节点接入"
  (5) 心跳保活：EchoRequest / EchoReply，ECHO_INTERVAL 缺省 1 s
  (6) 端口活性检查：IncOrch 每 PORT_PROBE_INTERVAL 以 EVT_PortProbe 驱动 AsicSync 读端口状态
  (7) 端口变化沿 ASIC_DB → STATE_DB 逐层上行，
      最终由 OpenINC 客户端以 AsyncEvent(PORT_STATUS) 报给 IncManager
  消息类型 BOOT_* / EVT_* 的含义与上下文见 2.4 节
```

图 2　交换机初始化：自举、能力查询、接入与保活、端口活性

#### 2.3.2 系统初始化

这是《控制平面-集群》2.4 节"系统初始化"在交换机一侧的映像。本流程只有状态读取与 OpenINC 协议消息，不产生本机消息：能力已在 2.3.1 节备好在 STATE_DB，LLDP 收发由 OpenINC 客户端直接完成。

1. OpenINC 客户端接到 IncManager 的 CapabilityRequest（IncManager 侧 INIT_CapReq）；

2. OpenINC 客户端读取 STATE_DB（INC_SWITCH_CAPABILITY|switch 与全部 INC_PORT|*），组装 CapabilityReply 回给 IncManager（IncManager 侧据此写入物理状态）；

3. OpenINC 客户端接到 IncManager 的 EmitLldp(port_id, tlv)（IncManager 侧 INIT_LldpSend），要求从指定端口发出拓扑探索报文；

4. OpenINC 客户端经该端口的主机接口（netdev）发出 LLDP 帧，TLV 中携带本节点 node_id 与本端口 port_id（3.3 节）；

5. OpenINC 客户端从某端口的主机接口收到邻居发来的 LLDP 帧后，解析对端 node_id / port_id，以 AsyncEvent(LLDP_RECEIVED) 发给 IncManager（IncManager 侧 INIT_LldpRecv）；

6. IncManager 每 LLDP_INTERVAL（缺省 5 s）重新下发 EmitLldp，重复第 3–5 步；本机不自行发起探索。

```mermaid
sequenceDiagram
    participant M as IncManager
    participant C as OpenIncCli
    participant N as Neighbor
    M->>C: CapabilityRequest
    C->>C: read STATE_DB
    C-->>M: CapabilityReply
    M->>C: EmitLldp(port)
    C->>N: LLDP frame via netdev
    N-->>C: LLDP frame from neighbor
    C-->>M: AsyncEvent(LLDP_RECEIVED)
    loop every LLDP_INTERVAL
      M->>C: EmitLldp(port)
    end
```

```text
  (1) IncManager 请求能力（集群册 3.3.2 节）
  (2) OpenINC 客户端读取 STATE_DB 组装 CapabilityReply；本流程不经 IncOrch / AsicSync
  (3) IncManager 逐端口下发 EmitLldp，TLV 由 IncManager 给定、内含本节点与本端口标识
  (4) OpenINC 客户端经该端口的主机接口发帧；邻居的 OpenINC 客户端从对应端口收到
  (5) 收到邻居的 LLDP 帧后解析对端标识，以 AsyncEvent(LLDP_RECEIVED) 上报
  (6) 周期重探由 IncManager 驱动（LLDP_INTERVAL），本机不自行发起
```

图 3　系统初始化：能力上报与拓扑探索（交换机侧）

#### 2.3.3 通信组初始化

IncManager 为一个通信组向本机下发的配置，按《控制平面-集群》3.3.4 节分四个类别、四条 ApplyRules(RuleBatch) 依次到达：RB → CTX → EP → TBL（IncManager 侧每条对应一个 CRT_SwitchCfg）。每一条在本机走同一条链路：

1. IncManager 通知 OpenINC 客户端配置安装规则：ApplyRules(RuleBatch{gid, category, ...})；

2. OpenINC 客户端把该类别的对象写入 APPL_DB（2.2.2 节的表项，oper_status = PENDING），通过 GRP_ApplWritten 类型消息（上下文：gid、category、键列表、xid）通知 IncOrch；

3. IncOrch 读取 APPL_DB，校验依赖（4.3 节），把对象翻译、拆解为 ASIC_DB 的小表（4.2 节）写入 ASIC_DB（oper_status = PENDING），通过 GRP_AsicWritten 类型消息（上下文：gid、category、ASIC_DB 键列表）通知 AsicSync；

4. AsicSync 读取 ASIC_DB，按键列表的顺序经 SAI / SDK 配置芯片，逐行回填 oper_status 与 sai_oid，通过 GRP_AsicDone 类型消息（上下文：gid、category、成功 / 失败的键与错误码）通知 IncOrch；

5. IncOrch 把结果回填到 APPL_DB 的 oper 字段，通过 GRP_Done 类型消息（上下文：gid、category、xid、ok、错误码）通知 OpenINC 客户端；OpenINC 客户端以 RuleBatchAck 回复 IncManager（IncManager 侧 CRT_SwitchCfged）。

注（配置失败）：任何一步配置不成功——AsicSync 的 SAI 调用返回错误、IncOrch 校验或拆解失败——MUST 向上层通知数据平面异步事件：AsicSync 通过 EVT_AsicFault 类型消息报告 IncOrch，IncOrch 先回滚本批次已安装的行（4.3 节），再通过 EVT_Async 类型消息逐层上报 OpenINC 客户端，由 OpenINC 客户端以 AsyncEvent(CONTEXT_FAULT) 报告 IncManager；同时该批次的 RuleBatchAck 以 ok = false 与错误码返回。IncManager 收到失败回执后按集群册 3.3.4 节第 4 条对整组做逆序回滚，本机只负责本批次内的回滚。

```mermaid
sequenceDiagram
    participant M as IncManager
    participant C as OpenIncCli
    participant O as IncOrch
    participant S as AsicSync
    participant E as IncEngine
    M->>C: ApplyRules(RuleBatch)
    C->>C: write APPL_DB, oper_status=PENDING
    C->>O: GRP_ApplWritten
    O->>O: read APPL_DB, check and decompose, write ASIC_DB
    O->>S: GRP_AsicWritten
    S->>S: read ASIC_DB
    S->>E: SAI create / set
    E-->>S: status=OK, oid
    S->>S: write ASIC_DB oper fields
    S-->>O: GRP_AsicDone
    O->>O: write APPL_DB oper fields
    O-->>C: GRP_Done
    C-->>M: RuleBatchAck
    Note over M,E: Repeat in RB → CTX → EP → TBL order
    alt configuration failure
      E-->>S: status=FAIL
      S->>S: write ASIC_DB oper fields
      S-->>O: EVT_AsicFault
      O->>O: rollback batch, write APPL_DB FAILED
      O-->>C: EVT_Async and GRP_Done(FAILED)
      C-->>M: AsyncEvent(CONTEXT_FAULT)
      C-->>M: RuleBatchAck(FAIL)
    end
```

```text
  (1)  IncManager 逐类别下发 ApplyRules（RB → CTX → EP → TBL），图中以 RB 为例
  (2)  OpenINC 客户端写入 APPL_DB（oper_status=PENDING），以 GRP_ApplWritten 交给 IncOrch
  (3)  IncOrch 读取 APPL_DB，校验依赖，拆解为 ASIC_DB 小表并写入（4.2 节），
       以 GRP_AsicWritten 交给 AsicSync
  (4)  AsicSync 读取 ASIC_DB，按键序经 SAI / SDK 配置芯片，回填 oper_status 与 sai_oid
  (5)  IncOrch 把结果回填 APPL_DB 的 oper 字段，以 GRP_Done 交给 OpenINC 客户端
  (6)  OpenINC 客户端以 RuleBatchAck 回复 IncManager（IncManager 侧 CRT_SwitchCfged）
  (7)  CTX、EP、TBL 三个类别各重复一遍 (1)–(6)，顺序由 IncManager 的发布次序保证
  (8)  失败分支：SAI 返回错误，AsicSync 以 EVT_AsicFault 报告；IncOrch 回滚本批已装的行并回填 FAILED
  (9)  IncOrch 以 EVT_Async 逐层上报，OpenINC 客户端以 AsyncEvent(CONTEXT_FAULT) 报告 IncManager，
       同时 RuleBatchAck 携带 ok=false 与错误码
  消息类型 GRP_* / EVT_* 的含义与上下文见 2.4 节
```

图 4　通信组初始化：一条 RuleBatch 的四级落库与失败上报

#### 2.3.4 通信组销毁

销毁是安装的逆过程。IncManager 按与安装相反的类别顺序 TBL → EP → CTX → RB 下发 ApplyRules(RuleBatch{is_delete = true})（IncManager 侧 DSTR_SwitchDel）：

1. IncManager 通知 OpenINC 客户端删除规则；

2. OpenINC 客户端删除 APPL_DB 中该类别、该组的表项，通过 DEL_ApplDeleted 类型消息（上下文：gid、category、被删键列表、xid）通知 IncOrch；

3. IncOrch 读取 ASIC_DB 的正向映射 INC_MAP:&lt;appl_key&gt; 推导出相关的小表行；共享行（调用、类别、出端点集合）先减引用计数，计数归零的行才删；把待删行的 oper_status 置 DELETE_PENDING（行本身保留，AsicSync 还需要其中的 sai_oid），通过 DEL_AsicDeleted 类型消息（上下文：gid、category、待删 ASIC_DB 键列表）通知 AsicSync；

4. AsicSync 读取 ASIC_DB，按键序经 SAI / SDK 删除芯片配置，通过 DEL_AsicDone 类型消息通知 IncOrch；IncOrch 这时才删除 ASIC_DB 中的行与映射，通过 DEL_Done 类型消息通知 OpenINC 客户端，OpenINC 客户端以 RuleBatchAck 回复 IncManager（IncManager 侧 DSTR_SwitchDeled）。

删除失败的处理与安装相同：EVT_AsicFault → EVT_Async → AsyncEvent(CONTEXT_FAULT)，RuleBatchAck 带 ok = false；已删的行不恢复，由 IncManager 决定重试或告警。

```mermaid
sequenceDiagram
    participant M as IncManager
    participant C as OpenIncCli
    participant O as IncOrch
    participant S as AsicSync
    participant E as IncEngine
    M->>C: ApplyRules(delete TBL)
    C->>C: delete APPL_DB rows
    C->>O: DEL_ApplDeleted
    O->>O: read INC_MAP, decrement refs, mark DELETE_PENDING
    O->>S: DEL_AsicDeleted
    S->>S: read ASIC_DB sai_oid
    S->>E: SAI remove
    E-->>S: status
    S-->>O: DEL_AsicDone
    O->>O: delete ASIC_DB rows and mappings
    O-->>C: DEL_Done
    C-->>M: RuleBatchAck
    Note over M,E: Repeat in TBL → EP → CTX → RB order
```

```text
  (1) IncManager 逐类别下发 ApplyRules(is_delete)，顺序与安装相反（TBL → EP → CTX → RB），
      图中以 TBL 为例
  (2) OpenINC 客户端删除 APPL_DB 表项，以 DEL_ApplDeleted 把被删键交给 IncOrch
  (3) IncOrch 据 INC_MAP 反推 ASIC_DB 行，共享行减引用计数；待删行置 DELETE_PENDING（4.4 节）
  (4) AsicSync 按键序删除芯片配置（需要行内的 sai_oid），完成后以 DEL_AsicDone 回报
  (5) IncOrch 此时才真正删除 ASIC_DB 行与映射，以 DEL_Done 交给 OpenINC 客户端
  (6) OpenINC 客户端以 RuleBatchAck 回复 IncManager（IncManager 侧 DSTR_SwitchDeled）
  (7) EP、CTX、RB 三个类别各重复一遍
  消息类型 DEL_* 的含义与上下文见 2.4 节
```

图 5　通信组销毁：一条删除 RuleBatch 的四级回退

#### 2.3.5 一致性检查

对应《控制平面-集群》6.1 节的周期巡检（IncManager 侧 AUDIT_Request / AUDIT_Reply）与重连后的核对：

1. IncManager 通知 OpenINC 客户端进行检查：ReadState(filter)；

2. OpenINC 客户端通过 CHK_Request 类型消息（上下文：xid、对象类型过滤）通知 IncOrch 读取芯片配置；IncOrch 通过 CHK_AsicRead 类型消息通知 AsicSync 读取芯片配置；

3. AsicSync 经 SAI / SDK 读回芯片上的全部 INC 对象，通过 CHK_AsicReply 类型消息（上下文：对象列表，可分片）通知 IncOrch；IncOrch 把小表反向合成为集群语义的对象（LookupRule / Endpoint / SramRange / 上下文，4.6 节），通过 CHK_Reply 类型消息（上下文：对象列表、seq、MORE）通知 OpenINC 客户端；OpenINC 客户端以 ReadStateReply（流式，MORE 标志）回复 IncManager，由 IncManager 与其配置状态比对。

本机不自行比对、不自行修复：读回的是芯片实际内容，比对的基准（配置意图）在 IncManager 的 INC_DB 里。若实现方希望本机也做一次快速自检，MAY 由 IncOrch 把读回结果与 APPL_DB 比对并只在不一致时上报 EVT_Async，但这不替代 IncManager 的巡检。

```mermaid
sequenceDiagram
    participant M as IncManager
    participant C as OpenIncCli
    participant O as IncOrch
    participant S as AsicSync
    participant E as IncEngine
    M->>C: ReadState(filter)
    C->>O: CHK_Request
    O->>S: CHK_AsicRead
    S->>E: SAI get all INC objects
    E-->>S: objects
    S-->>O: CHK_AsicReply xN
    O->>O: recompose small tables
    O-->>C: CHK_Reply xN
    C-->>M: ReadStateReply xN
```

```text
  (1) IncManager 下发 ReadState(filter)，filter 指定对象类型（集群册 3.3.6 节）
  (2) OpenINC 客户端以 CHK_Request 交给 IncOrch，IncOrch 以 CHK_AsicRead 交给 AsicSync
  (3) AsicSync 经 SAI / SDK 读回芯片上的全部 INC 对象，以 CHK_AsicReply 交回（可分片）
  (4) IncOrch 把小表反向合成为集群语义对象（4.6 节），以 CHK_Reply 交给 OpenINC 客户端
  (5) OpenINC 客户端以流式 ReadStateReply 回复，MORE 标志表示后续还有分片
  消息类型 CHK_* 的含义与上下文见 2.4 节
```

图 6　一致性检查：芯片配置读回与反向合成

### 2.4 消息类型目录

本机总线上的全部消息类型。同一类型只有一种含义、一个发布方、一个订阅方；通道名 = inc: + 类型小写（6.1 节）。

BOOT —— 交换机初始化（2.3.1 节、图2）

| 类型 | 发布方 → 订阅方 | 含义 | 上下文 | 对应 |
| --- | --- | --- | --- | --- |
| BOOT_CapQuery | IncOrch → AsicSync | 请求查询芯片与设备能力 | generation | 2.3.1 |
| BOOT_CapReply | AsicSync → IncOrch | 能力已写入ASIC_DB | generation、端口数、ok 或错误码 | 2.3.1 |
| BOOT_Ready | IncOrch → OpenINC 客户端 | STATE_DB 已就绪，可以接入 IncManager | generation | 2.3.1 |

GRP —— 通信组初始化（2.3.3 节、图4）

| 类型 | 发布方 → 订阅方 | 含义 | 上下文 | 对应 |
| --- | --- | --- | --- | --- |
| GRP_ApplWritten | OpenINC 客户端 → IncOrch | 一个类别的配置已写入APPL_DB | gid、category、APPL_DB 键列表、xid | 2.3.3 |
| GRP_AsicWritten | IncOrch → AsicSync | 拆解后的小表已写入ASIC_DB | gid、category、ASIC_DB 键列表（按安装顺序） | 2.3.3 |
| GRP_AsicDone | AsicSync → IncOrch | 芯片配置完成 | gid、category、成功键列表、失败键与 SAI 状态码 | 2.3.3 |
| GRP_Done | IncOrch → OpenINC 客户端 | 本批次安装结果 | gid、category、xid、ok、错误码 | 2.3.3 |

DEL —— 通信组销毁（2.3.4 节、图5）

| 类型 | 发布方 → 订阅方 | 含义 | 上下文 | 对应 |
| --- | --- | --- | --- | --- |
| DEL_ApplDeleted | OpenINC 客户端 → IncOrch | 一个类别的配置已从APPL_DB 删除 | gid、category、被删键列表、xid | 2.3.4 |
| DEL_AsicDeleted | IncOrch → AsicSync | 待删小表行已置DELETE_PENDING | gid、category、ASIC_DB 键列表（按删除顺序） | 2.3.4 |
| DEL_AsicDone | AsicSync → IncOrch | 芯片配置已删除 | gid、category、成功 / 失败键与 SAI 状态码 | 2.3.4 |
| DEL_Done | IncOrch → OpenINC 客户端 | 本批次删除结果 | gid、category、xid、ok、错误码 | 2.3.4 |

CHK —— 一致性检查（2.3.5 节、图6）

| 类型 | 发布方 → 订阅方 | 含义 | 上下文 | 对应 |
| --- | --- | --- | --- | --- |
| CHK_Request | OpenINC 客户端 → IncOrch | 请求读回芯片配置 | xid、对象类型过滤 | 2.3.5 |
| CHK_AsicRead | IncOrch → AsicSync | 请求 AsicSync 读回 | xid、对象类型过滤 | 2.3.5 |
| CHK_AsicReply | AsicSync → IncOrch | 芯片对象读回结果 | xid、ASIC_DB 形态的对象列表、seq、MORE | 2.3.5 |
| CHK_Reply | IncOrch → OpenINC 客户端 | 反向合成后的集群语义对象 | xid、对象列表、seq、MORE | 2.3.5 |

EVT —— 运行时事件与故障上报（2.3.1 节第 5 步、2.3.3 节注）

| 类型 | 发布方 → 订阅方 | 含义 | 上下文 | 对应 |
| --- | --- | --- | --- | --- |
| EVT_PortProbe | IncOrch → AsicSync | 周期性端口活性检查 | 端口列表（空 = 全部） | 2.3.1 |
| EVT_PortChanged | AsicSync → IncOrch | 端口运行状态变化，已写入ASIC_DB | port_id、oper_state、时间戳 | 2.3.1 |
| EVT_PortStatus | IncOrch → OpenINC 客户端 | 端口状态变化，已写入STATE_DB | port_id、oper_state | 2.3.1 |
| EVT_AsicFault | AsicSync → IncOrch | 配置失败或芯片故障 | 类型（CFG_FAIL / CONTEXT_FAULT / GROUP_TIMEOUT / LINK_DEGRADED / RESOURCE_ALERT）、gid、键、SAI 状态码、detail | 2.3.3、5.3 |
| EVT_Async | IncOrch → OpenINC 客户端 | 需上报 IncManager 的数据面异步事件 | AsyncEvent 的类型与字段（集群册 7.1.3 节） | 2.3.3、4.5 |

EVT_Async 的类型集合与集群册 AsyncEvent.type 一致；EVT_AsicFault 的 CFG_FAIL 由 IncOrch 映射为 CONTEXT_FAULT 上报，其余类型原样透传。

## 3 OpenINC 客户端

OpenINC 客户端是 IncAgent 的北向模块，只做三件事：维持与 IncManager 的连接并按 OpenINC 协议收发；把下发的配置原样写成 APPL_DB 表项、把 STATE_DB 的物理状态原样组装成能力上报；收发 LLDP 帧。它不解释配置内容，也不碰 ASIC_DB。2.3 节已完整给出它参与的流程，本节只补充协议子集、在途请求与 LLDP 三点。

### 3.1 实现的 OpenINC 协议子集

本机作为 IncAgent 连接（集群册 3.1.3 节，端口 6675，TLS 1.3），实现集群册 7.1.2 节两个服务中与交换机有关的部分：

| 方向 | RPC | 本机动作 | 对应流程 |
| --- | --- | --- | --- |
| 本机 → IncManager | Hello / Echo | 建连、版本协商、保活；Hello 携带 node_uuid、角色 SWITCH | 2.3.1 |
| IncManager → 本机 | GetCapabilities(CapabilityRequest) | 读STATE_DB，回 CapabilityReply | 2.3.2 |
| IncManager → 本机 | EmitLldp(EmitLldpRequest) | 经指定端口的主机接口发出 LLDP 帧 | 2.3.2 |
| IncManager → 本机 | ApplyRules(RuleBatch) | 写 / 删APPL_DB，发 GRP_ApplWritten / DEL_ApplDeleted，等 GRP_Done / DEL_Done 后回 RuleBatchAck | 2.3.3、2.3.4 |
| IncManager → 本机 | ReadState(ReadStateRequest) | 发CHK_Request，收 CHK_Reply 分片后以流式 ReadStateReply 回复 | 2.3.5 |
| 本机 → IncManager | ReportAsync(AsyncEvent) | 端口状态、LLDP 收报、数据面异步事件（来自EVT_PortStatus / EVT_Async / 本机 LLDP 接收） | 2.3.1、2.3.2、2.3.3 |

ApplyHostConfig 只对 CommLib 连接有效，本机不实现。

### 3.2 状态访问与在途请求

- 读：只读 STATE_DB（INC_SWITCH_CAPABILITY|switch、INC_PORT|*）。能力上报直接读取，不缓存；BOOT_Ready 之前收到 CapabilityRequest MUST 延迟应答直至就绪，超过 CAP_READY_TIMEOUT（缺省 10 s）则回错误。

- 写：只写 APPL_DB 的意图字段：开机时的 INC_PORT_IP:*，以及 RuleBatch 按 2.2.2 节映射成的表项；写入 MUST 以一条 RuleBatch 为单位用 MULTI / EXEC 成批提交，成功后才发消息。删除同理。

- 在途请求：OpenINC 客户端在内存里维护 xid → (gid, category, 截止时间)；GRP_Done / DEL_Done / CHK_Reply 的上下文携带 xid，据此回复对应的 RPC。超过 RULE_APPLY_TIMEOUT（缺省 5 s，与集群册第 9 节一致）未收到结果，回 RuleBatchAck(ok = false, TIMEOUT)，并把 APPL_DB 中该批次表项的 oper_status 留给 IncOrch 处理，不自行回退。

- 进程重启后在途请求全部丢失且无需恢复：IncManager 会按超时重发或回滚。

### 3.3 LLDP 收发

- 发送：EmitLldp 给出 port_id 与 TLV 载荷；OpenINC 客户端通过该端口的主机接口（Linux netdev，由 AsicSync 在开机时经 SAI host interface 为每个物理端口创建，5.1 节）以原始套接字发出以太网类型 0x88CC 的 LLDP 帧，TLV 原样携带（其中含本节点 node_id 与本端口 port_id）。

- 接收：OpenINC 客户端在全部端口的主机接口上监听 0x88CC 帧，只处理 TLV 中带 INC 节点标识的帧，解析出对端 node_id / port_id，连同本端口 port_id 以 AsyncEvent(LLDP_RECEIVED) 上报；其余 LLDP 帧忽略。

- 本机不维护邻居表：链路由 IncManager 合成（集群册 3.3.3 节）。

## 4 IncOrch 模块

IncOrch 位于 OpenINC 客户端与 AsicSync 之间，将 APPL_DB 中按 IncManager 语义表达的配置转换为 ASIC_DB 中与芯片相关的配置。它负责控制安装顺序、支持回滚、推导删除操作，并从硬件读回结果重建上层配置。

### 4.1 职责与瞬时状态

| 职责 | 输入 | 输出 | 详见 |
| --- | --- | --- | --- |
| 翻译与拆解 | APPL_DB 的一个类别批次 | ASIC_DB 小表行 + INC_MAP 映射 | 4.2 |
| 顺序校验与回滚 | 批次的依赖关系、AsicSync 的结果 | APPL_DB oper 字段、本批次逆序删除 | 4.3 |
| 删除的反向推导 | 被删的APPL_DB 键 | 待删的ASIC_DB 行（含引用计数） | 4.4 |
| 物理状态中继与故障上报 | ASIC_DB 物理状态、EVT_* | STATE_DB、EVT_PortStatus / EVT_Async | 4.5 |
| 读回的反向合成 | CHK_AsicReply 的小表行 | 集群语义对象 | 4.6 |

IncOrch 不保存持久状态：拆解结果、映射与引用计数全部在 ASIC_DB（INC_MAP 与各共享行的 ref_count），重启后从 APPL_DB 与 ASIC_DB 重建；内存里只有在途批次（gid + category → 已发出的 ASIC 键列表、截止时间）与预置的类别 profile 表（4.2 节第 2 步）。

### 4.2 CRT_SwitchCfg 的拆解：从 RuleBatch 到 ASIC_DB 小表

IncManager 的 CRT_SwitchCfg 经 OpenINC 服务器变成四条 ApplyRules(RuleBatch)，OpenINC 客户端把它们按 2.2.2 节写成 APPL_DB 表项。IncOrch 对每个类别的拆解规则如下（h(·) 表示对内容做规范化后取稳定哈希，作为共享行的键）：

RB 类别：INC_RB:&lt;gid&gt; → ASIC_STATE:INC_RB:&lt;rb_id&gt;，一比一，字段原样。

CTX 类别：INC_CONTEXT:&lt;gid&gt; → ASIC_STATE:INC_CONTEXT:&lt;context_id&gt;，context_id = gid；把 rb_id 与 INC_RB.layout[] 展开为三个指针 rb_payload / rb_degree / rb_arrived（各指向同一资源块内按 layout 划分的段）。同时按 mode 确认本模式的 INC_CLASS_PROFILE 已预置（下表），未预置则此时写入：

| class_profile_id | class | action_chain（数据面模块序列） | ack_policy | 模式 |
| --- | --- | --- | --- | --- |
| m2_ctrl | CTRL | SET_INVOCATION | — | Mode-II |
| m2_up | UP_DATA | CHECK_DUP, AGGREGATE, RECYCLE, REPLICATE, TRANSLATE, FORWARD | — | Mode-II |
| m2_down | DOWN_DATA | REPLICATE, TRANSLATE, FORWARD | — | Mode-II |
| m2_ack | ACK | TRANSLATE, FORWARD | REFLECT | Mode-II |
| m2_nak | NAK | TRANSLATE, FORWARD | REFLECT | Mode-II |
| m3_ctrl | CTRL | SET_INVOCATION | — | Mode-III |
| m3_data | DATA | CHECK_WINDOW, CHECK_DUP, SEND_ACK, AGGREGATE, REPLICATE, TRANSLATE, FORWARD | PER_HOP | Mode-III |
| m3_ack | ACK | RECEIVE_ACK, ADVANCE_WINDOW, RECYCLE | CONSUME | Mode-III |

动作链与《概况和数据平面》6.1 节图7（Mode-II）、7.1 节图9（Mode-III）的模块流水线一一对应；Mode-I 由芯片全栈终结 RoCE，不经查询表拆解，本册不展开。

EP 类别：INC_ENDPOINT:&lt;gid&gt;:&lt;ep_id&gt; → ASIC_STATE:INC_ENDPOINT:&lt;gid&gt;:&lt;ep_id&gt;，local_ip 由 INC_PORT_IP:&lt;port_id&gt; 连接得到，local_qp = qp，egress_port = port_id；Mode-III 时按 INC_PIPE 的 from_eps[] / to_eps[] 反填每个端点的 to_pipe / from_pipe。INC_PIPE:&lt;gid&gt;:&lt;pipe_id&gt; → ASIC_STATE:INC_PIPE:&lt;gid&gt;:&lt;pipe_id&gt;，direction 由 to_eps 是否为根方向判定（AGGREGATE / BROADCAST）。

Mode-III 根节点只有一个管道，连接上行数据报文和下行结果报文；该管道完成聚合后直接向子方向输出结果，不拆成独立的上行管道和下行管道。

TBL 类别（大表拆解）：对每条 INC_LOOKUP_RULE:&lt;gid&gt;:&lt;rule_id&gt;：

1. 调用：call_profile_id = h(invocation.primitive, invocation.operator, INC_CONTEXT.data_type)；ASIC_STATE:INC_CALL_PROFILE:&lt;id&gt; 不存在则创建（ref_count = 1），存在则 ref_count += 1；

2. 类别：class_profile_id 取上表中与 (mode, class) 对应的预置行，ref_count += 1；

3. 出端点集合：replication_group_id = h(sorted(outs[].ep_id))；ASIC_STATE:INC_REPLICATION_GROUP:&lt;id&gt; 不存在则创建 {members = outs[]}，存在则 ref_count += 1；

4. 管道（仅 Mode-III）：pipe_id = 该规则入端点 ep 的 to_pipe（DATA 类）或 from_pipe（ACK 类）；

5. 绑定（与调用无关的部分，共享行）：binding_id = h(gid, ep, class_profile_id, pipe_id)；ASIC_STATE:INC_FLOW_BINDING:&lt;binding_id&gt; = {context_id = gid, endpoint_id = ep, class_profile_id, pipe_id} 不存在则创建（ref_count = 1），存在则 ref_count += 1——同一端点、同一类别下的各个调用共用一行绑定；

6. 匹配（随调用的部分，每规则一行）：写 ASIC_STATE:INC_FLOW_MATCH:&lt;rule_id&gt; = {sip, dip, dest_qp} ← match_tuple, opcode ← match_opcode, priority ← 按 class 取固定优先级（CTRL 最高）, call_profile_id, replication_group_id, binding_id——replication_group_id 依据本行的 call_profile_id 配置，即取该调用下 LookupRule.outs[] 对应的集合；

7. 映射：写 ASIC_STATE:INC_MAP:INC_LOOKUP_RULE:&lt;gid&gt;:&lt;rule_id&gt; = {asic_keys = [FLOW_MATCH, FLOW_BINDING, CALL_PROFILE, CLASS_PROFILE, REPLICATION_GROUP 的键]}。

GRP_AsicWritten 的键列表 MUST 按依赖顺序排列：共享行（CALL_PROFILE / CLASS_PROFILE / REPLICATION_GROUP / FLOW_BINDING）在前，FLOW_MATCH 最后——匹配行一旦生效报文就会命中，必须最后写。

示例：交换机 S1 在 Mode-II 下的一个 AllReduce 组（gid = 7，与《概况和数据平面》6.2 节的表项示例同一场景：入端点 ep2 收主机 host1 的上行数据，ep5 收父交换机的下行结果，本机把上行聚合结果经 ep5 上送、把下行结果复制给 ep2、ep4）。APPL_DB 里的三条查询表规则：

```text
INC_LOOKUP_RULE:7:r2  match_tuple=(host1, s1, ep2.qp) match_opcode=SEND  invocation=(ALLREDUCE, SUM)
                      class=UP_DATA   ctx=7  ep=ep2  fanin=2  outs=[ep5]
INC_LOOKUP_RULE:7:r4  match_tuple=(parent, s1, ep5.qp) match_opcode=SEND invocation=(ALLREDUCE, SUM)
                      class=DOWN_DATA ctx=7  ep=ep5  fanin=-  outs=[ep2, ep4]
INC_LOOKUP_RULE:7:r5  match_tuple=(host1, s1, ep2.qp) match_opcode=ACK   invocation=(ALLREDUCE, SUM)
                      class=ACK       ctx=7  ep=ep2  fanin=-  outs=[ep2]
```

拆解后的 ASIC_DB（h(·) 以可读名代替）：

```text
ASIC_STATE:INC_FLOW_MATCH:r2        sip=host1  dip=s1  dest_qp=ep2.qp  opcode=SEND  priority=20
                                    call_profile_id=allreduce_sum_fp32  binding_id=b_ep2_up
                                    replication_group_id=rg_ep5
ASIC_STATE:INC_FLOW_MATCH:r4        sip=parent dip=s1  dest_qp=ep5.qp  opcode=SEND  priority=20
                                    call_profile_id=allreduce_sum_fp32  binding_id=b_ep5_down
                                    replication_group_id=rg_ep2_ep4
ASIC_STATE:INC_FLOW_MATCH:r5        sip=host1  dip=s1  dest_qp=ep2.qp  opcode=ACK   priority=30
                                    call_profile_id=allreduce_sum_fp32  binding_id=b_ep2_ack
                                    replication_group_id=rg_ep2
```

```text
ASIC_STATE:INC_FLOW_BINDING:b_ep2_up    context_id=7 endpoint_id=ep2 class_profile_id=m2_up   pipe_id=-
                                        ref_count=1
ASIC_STATE:INC_FLOW_BINDING:b_ep5_down  context_id=7 endpoint_id=ep5 class_profile_id=m2_down pipe_id=-
                                        ref_count=1
ASIC_STATE:INC_FLOW_BINDING:b_ep2_ack   context_id=7 endpoint_id=ep2 class_profile_id=m2_ack  pipe_id=-
                                        ref_count=1
```

```text
ASIC_STATE:INC_CALL_PROFILE:allreduce_sum_fp32
                                    primitive=ALLREDUCE operator=SUM data_type=FP32 ref_count=3
ASIC_STATE:INC_CLASS_PROFILE:m2_up               class=UP_DATA action_chain=CHECK_DUP,AGGREGATE,RECYCLE,
                                                 REPLICATE,TRANSLATE,FORWARD  ref_count=1
ASIC_STATE:INC_REPLICATION_GROUP:rg_ep5          members=ep5      ref_count=1
ASIC_STATE:INC_REPLICATION_GROUP:rg_ep2_ep4      members=ep2,ep4  ref_count=1
ASIC_STATE:INC_REPLICATION_GROUP:rg_ep2          members=ep2      ref_count=1
```

```text
ASIC_STATE:INC_CONTEXT:7            mode=II fanin=2 is_root=false
                                    rb_payload=rb9:0 rb_degree=rb9:1 rb_arrived=-
                                    array_n=4096 window_w=2048 reproducible=false
ASIC_STATE:INC_ENDPOINT:7:ep2       local_ip=10.0.1.1 local_qp=0x1a2 egress_port=Ethernet4 psn_init=0
ASIC_STATE:INC_MAP:INC_LOOKUP_RULE:7:r2   asic_keys=INC_FLOW_MATCH:r2,INC_FLOW_BINDING:b_ep2_up,
                                          INC_CALL_PROFILE:allreduce_sum_fp32,INC_CLASS_PROFILE:m2_up,
                                          INC_REPLICATION_GROUP:rg_ep5
```

三条规则共用一行调用 profile（ref_count = 3），大表里重复三次的 (ALLREDUCE, SUM) 只存了一份。若 IncManager 再为同一组预装 Reduce、Broadcast 的调用行（2N + 1 规则族），只新增匹配行及其出端点集合，b_ep2_up 等绑定行原样复用、ref_count 递增；一个组再多几十条规则，共享行也不再增加——这就是"极小化表项规模"的含义。

### 4.3 顺序、校验与回滚

1. 依赖存在性：处理 CTX 批次时 INC_RB:&lt;gid&gt; MUST 已在 APPL_DB 且 oper_status = INSTALLED；EP 依赖 CTX；TBL 依赖 CTX 与所引用的全部 EP。缺失即整批失败，reason = DEPENDENCY_MISSING，不等待、不重试——顺序由 IncManager 的发布次序保证（集群册 3.3.4 节），到本机仍缺失说明上游已出错；

2. 能力校验：mode ∈ supported_modes、fanin ≤ max_fanin、array_n ≥ 2 · window_w（《概况和数据平面》6.8 节）、资源块区间不越过 sram_total_bytes、端点 / 管道 / 上下文数不超 max_*；违反即整批失败，reason 取集群册错误码（BAD_ACTION / BAD_MATCH / RESOURCE_EXHAUSTED / CONTEXT_NOT_FOUND）；

3. 批内原子：一批的行要么全部 INSTALLED，要么全部回退。GRP_AsicDone 报告部分失败时，IncOrch 对已成功的行按相反顺序发一条内部的 DEL_AsicDeleted，等 DEL_AsicDone 后删除本批全部行与映射，共享行的 ref_count 回退，APPL_DB 该批表项 oper_status = FAILED；

4. 批间：本机不做跨批回滚。一个类别失败后，IncManager 收到 RuleBatchAck(ok = false) 即按集群册 3.3.4 节第 4 条对整组逆序回滚，会以 DSTR_SwitchDel 逐类别下发删除，本机按 2.3.4 节处理即可。

### 4.4 删除的反向推导

DEL_ApplDeleted 到达时 APPL_DB 的表项已被 OpenINC 客户端删除，IncOrch 手里只有键。它据 ASIC_STATE:INC_MAP:&lt;appl_key&gt; 反推：

1. 对映射里的每个 ASIC_DB 键：非共享行直接列入待删；共享行 ref_count -= 1，归零才列入待删；

2. 待删行置 oper_status = DELETE_PENDING，行与 sai_oid 保留；

3. DEL_AsicDeleted 的键列表按与安装相反的顺序排列：FLOW_MATCH 最先（先让报文不再命中），然后引用计数归零的共享行（FLOW_BINDING / REPLICATION_GROUP / CALL_PROFILE / CLASS_PROFILE）；

4. DEL_AsicDone 后删除这些行与 INC_MAP 表项。

映射只在 ASIC_DB 里，因此 IncOrch 重启不影响删除；共享行的 ref_count 也在 ASIC_DB 里，多个组之间的共享由它保证不会被误删。

### 4.5 物理状态中继与故障上报

- 能力：BOOT_CapReply 后读取 ASIC_STATE:INC_SWITCH_CAPABILITY 与全部 ASIC_STATE:INC_PORT:*，把 INC_PORT_IP 的 ip 合入，写 STATE_DB，generation += 1；

- 端口：EVT_PortChanged 后更新 STATE_DB 的 INC_PORT|&lt;port_id&gt;.oper_state，发 EVT_PortStatus；端口 Down 时不自行改动该端口上端点的配置（fail-secure，集群册 6.2 节），由 IncManager 决策；

- 故障：EVT_AsicFault 映射为 EVT_Async：CFG_FAIL → CONTEXT_FAULT（附 gid、失败键、SAI 状态码），其余类型原样透传；RESOURCE_ALERT 另在 SRAM 已分配比例超过 SRAM_ALERT_THRESHOLD（缺省 90 %）时由 IncOrch 自己产生。

### 4.6 读回的反向合成

CHK_AsicReply 带回的是小表行。IncOrch 按 4.2 节的映射反向连接：从 FLOW_MATCH 取 call_profile_id 与 replication_group_id 还原 invocation 与 outs，按 binding_id 连接 FLOW_BINDING 再取 CLASS_PROFILE 还原 ctx / ep / class，合成一条 LookupRule{match_tuple, match_opcode, invocation, class, ctx, ep, fanin, outs}；INC_CONTEXT / INC_ENDPOINT / INC_PIPE / INC_RB 一比一还原为 TreeNode / Endpoint / 管道 / SramRange。gid 与 rule_id 从键取回，fanin 取自上下文。合成结果按集群册 3.3.6 节的对象类型过滤后分片交给 OpenINC 客户端。

## 5 AsicSync 模块

AsicSync 是 IncAgent 中唯一直接操作芯片的模块。它按 ASIC_DB 表项配置芯片，并将执行结果回填至对应表项。集群级配置语义由上层模块处理。

### 5.1 假设的芯片驱动接口

本册不绑定具体芯片。AsicSync 与芯片之间以 SAI INC experimental 扩展为假设接口（对象类型与 ASIC_DB 表一一对应），实现方 MAY 用厂商 SDK 或 P4Runtime 等价替换：

| ASIC_DB 表 | 假设的 SAI 对象类型 | 创建 / 删除 / 读取 |
| --- | --- | --- |
| INC_RB | SAI_OBJECT_TYPE_INC_RB | create_inc_rb / remove_inc_rb / get_inc_rb_attribute |
| INC_CONTEXT | SAI_OBJECT_TYPE_INC_CONTEXT | 同上；属性含MODE、FAN_IN、RB_PAYLOAD/DEGREE/ARRIVED（oid）、ARRAY_N、WINDOW_W |
| INC_ENDPOINT | SAI_OBJECT_TYPE_INC_ENDPOINT | 属性含LOCAL_IP、LOCAL_QP、EGRESS_PORT（oid）、PSN_INIT、TO_PIPE / FROM_PIPE（oid） |
| INC_PIPE | SAI_OBJECT_TYPE_INC_PIPE | 属性含DIRECTION、FAN_IN、PSN_START、SLOT_COUNT、WINDOW、端点 oid 列表 |
| INC_CALL_PROFILE | SAI_OBJECT_TYPE_INC_CALL_PROFILE | 属性含PRIMITIVE、OPERATOR、DATA_TYPE |
| INC_CLASS_PROFILE | SAI_OBJECT_TYPE_INC_CLASS_PROFILE | 属性含CLASS、ACTION_CHAIN（模块使能位图）、ACK_POLICY |
| INC_REPLICATION_GROUP | SAI_OBJECT_TYPE_INC_REPLICATION_GROUP | 属性含端点 oid 列表 |
| INC_FLOW_BINDING | SAI_OBJECT_TYPE_INC_FLOW_BINDING | 属性为四个外键 oid（上下文、端点、类别、管道） |
| INC_FLOW_MATCH | SAI_OBJECT_TYPE_INC_FLOW_MATCH | 属性含SIP、DIP、DEST_QP、OPCODE、PRIORITY、CALL_PROFILE（oid）、REPLICATION_GROUP（oid）、BINDING（oid） |
| INC_SWITCH_CAPABILITY | SAI_OBJECT_TYPE_SWITCH 的 INC 扩展属性 | get_switch_attribute：支持模式 / 原语 / 类型 / 算子、SRAM 总量与粒度、MAX_*、PAYLOAD_MTU_MAX |
| INC_PORT | SAI_OBJECT_TYPE_PORT（既有） | get_port_attribute：OPER_STATUS、SPEED、HW_LANE_LIST；create_hostif 为每端口建主机接口 |

批量接口（create_inc_*s / remove_inc_*s）SHOULD 支持：一个组的 TBL 批次常有 2N + 1 条规则（《概况和数据平面》6.5 节）。

### 5.2 安装、删除与读回

- 安装（GRP_AsicWritten）：按上下文键列表的顺序逐行 HGETALL，把行字段翻译成 SAI 属性、外键字段翻译成已回填的 sai_oid，调用 create_*；成功则回填 oper_status = INSTALLED 与 sai_oid，失败则回填 FAILED 与 SAI 状态码并停止处理本批余下的行；最后以 GRP_AsicDone 报告成功 / 失败键；

- 删除（DEL_AsicDeleted）：按键序读出 sai_oid，调用 remove_*；成功则把行的 oper_status 置 DELETED（行由 IncOrch 删除，4.4 节）；失败报告并继续处理余下的行（删除尽量多做）；

- 读回（CHK_AsicRead）：枚举芯片上全部 INC 对象（get_*_attribute 或厂商的 dump 接口），按 ASIC_DB 表形态组织，超过 READBACK_CHUNK（缺省 512 对象）分片，以 CHK_AsicReply 逐片交回。

AsicSync 对 ASIC_DB 只写物理状态、oper_status 与 sai_oid，MUST NOT 修改任何意图字段。

### 5.3 能力查询、端口探测与故障捕获

- 能力（BOOT_CapQuery）：get_switch_attribute 取能力，get_port_attribute 枚举端口，写 ASIC_STATE:INC_SWITCH_CAPABILITY 与 ASIC_STATE:INC_PORT:*，并为每个端口 create_hostif（供 OpenINC 客户端收发 LLDP，3.3 节）；

- 端口探测（EVT_PortProbe）：对列表中的端口 get_port_attribute(OPER_STATUS)，与 ASIC_DB 中的值比较，变化才写库并发 EVT_PortChanged；实现方 MAY 改用 SAI 的端口状态变化回调（port_state_change_notify）替代轮询；

- 故障捕获：注册芯片的故障回调或周期读计数（ECC、上下文超时、聚合槽溢出、SRAM 告警），映射为 EVT_AsicFault 的类型：CONTEXT_FAULT（缓冲损坏）、GROUP_TIMEOUT（重传超阈，事件接口见《概况和数据平面》第 12 节，容错处理见第 10 节）、LINK_DEGRADED、RESOURCE_ALERT。

### 5.4 与 SONiC syncd 的关系

AsicSync 在角色上等于 SONiC 的 syncd + 厂商 SAI 库。差别是本册让 IncOrch 直接写 ASIC_DB 的表项，不经 SONiC 的 sairedis 序列化通道；因此 ASIC_DB 里的 INC 表项是可读的 Hash 而不是 ASIC_STATE_KEY_VALUE_OP_QUEUE 里的操作流。在 SONiC 交换机上部署时，AsicSync 可作为独立进程与既有 syncd 共存（各管各的对象类型，共用同一 SAI 库实例需厂商支持），或作为 syncd 的插件实现。

## 6 系统实现方法参考

本节为实现参考（informational），不构成规范性约束。实现方 MAY 采用其他等效方案。

### 6.1 Redis 约定

- 实例：本机一个 Redis 实例（SONiC 交换机上即 database 容器里的那个），逻辑库沿用 SONiC 编号：APPL_DB = 0、ASIC_DB = 1、STATE_DB = 6，以 database_config.json 为准。它与 IncManager 的 INC_DB（集群册 7.3 节）是两台机器上的两个实例，互不相通，只经 OpenINC 协议对接；

- 键与值：每个表项一个 Hash；分隔符 STATE_DB 用 |，APPL_DB / ASIC_DB 用 :；列表型字段以逗号分隔或 JSON 数组存于单个字段；

- 消息：通道名 = inc: + 消息类型小写（inc:grp_applwritten）；消息为 JSON 信封 {type, msg_id, ts_ns, source, ctx}，与集群册 7.2.1 节相同；Redis Pub/Sub 为 at-most-once，消息不承载不可重建的信息——订阅者掉线重连后按 2.2 节的库重建：IncOrch 扫描 APPL_DB 中 oper_status = PENDING 的表项重新拆解，AsicSync 扫描 ASIC_DB 中 PENDING / DELETE_PENDING 的行重新执行；

- 可观测性：三个库 MAY 开启 keyspace 通知，供 CLI / 遥测订阅表项变化；三个模块自身不依赖 keyspace 通知，只依赖上述消息。

### 6.2 OpenINC 客户端伪代码

```text
// publish(type, ctx) / on_message(type, msg) 即 2.1 节定义二；db.read/write 即定义一
// wire.* 为 OpenINC 协议（集群册 7.1.2 节）
```

```text
boot():                                                   // 2.3.1 第 1 步
    for port in local_config.ports:
        appl.write("INC_PORT_IP:" + port.id, {ip: port.ip, prefix_len: port.prefix, mac: port.mac})
    wait_message("BOOT_Ready")                            // 2.3.1 第 2 步结束
    conn = wire.connect(local_config.manager_addr, tls)   // 2.3.1 第 3 步
    reply = conn.Hello(versions=SUPPORTED, role=SWITCH, node_uuid=UUID)
    if not reply.accepted: retry_later(); return
    start_timer(ECHO_INTERVAL, echo)                      // 2.3.1 第 4 步
    start_lldp_listener()                                 // 3.3 节
```

```text
on_rpc("GetCapabilities", req):                           // 2.3.2 第 1–2 步
    cap = state.read("INC_SWITCH_CAPABILITY|switch")
    ports = state.read_all("INC_PORT|*")
    return CapabilityReply(node_role=SWITCH, **cap, ports=ports)
```

```text
on_rpc("EmitLldp", req):                                  // 2.3.2 第 3–4 步
    netdev(req.port_id).send_raw(ethertype=0x88CC, payload=req.tlv_payload)
    return Ack()
```

```text
on_lldp_frame(port_id, frame):                            // 2.3.2 第 5 步
    peer = parse_inc_tlv(frame)
    if peer: wire.ReportAsync(AsyncEvent(LLDP_RECEIVED, port_id=port_id,
                                         peer_node_id=peer.node_id, peer_port_id=peer.port_id))
```

```text
on_rpc("ApplyRules", batch):                              // 2.3.3 / 2.3.4
    keys = map_to_appl_keys(batch)                        // 2.2.2 节的映射
    if not batch.is_delete:
        appl.write_many(keys, objects_of(batch), oper_status=PENDING)   // MULTI/EXEC
        publish("GRP_ApplWritten", {gid: batch.gid, category: batch.category,
                                    keys: keys, xid: batch.xid})
        done = wait_message("GRP_Done", xid=batch.xid, timeout=RULE_APPLY_TIMEOUT)
    else:
        appl.delete_many(keys)
        publish("DEL_ApplDeleted", {gid: batch.gid, category: batch.category,
                                    keys: keys, xid: batch.xid})
        done = wait_message("DEL_Done", xid=batch.xid, timeout=RULE_APPLY_TIMEOUT)
    if done is None: return RuleBatchAck(ok=false, error=TIMEOUT)
    return RuleBatchAck(ok=done.ok, error=done.error)
```

```text
on_rpc("ReadState", req):                                 // 2.3.5
    publish("CHK_Request", {xid: req.xid, filter: req.filter})
    for chunk in wait_messages("CHK_Reply", xid=req.xid):
        yield ReadStateReply(objects=chunk.objects, seq=chunk.seq, MORE=chunk.MORE)
```

```text
on_message("EVT_PortStatus", msg):                        // 2.3.1 第 5 步
    wire.ReportAsync(AsyncEvent(PORT_STATUS, port_id=msg.port_id, detail=msg.oper_state))
```

```text
on_message("EVT_Async", msg):                             // 2.3.3 注
    wire.ReportAsync(AsyncEvent(msg.type, node_id=SELF, detail=msg.detail))
```

### 6.3 IncOrch 伪代码

```text
boot():                                                   // 2.3.1 第 2 步
    preload_class_profiles()                              // 4.2 节的预置表，写 ASIC_DB
    publish("BOOT_CapQuery", {generation: gen})
    wait_message("BOOT_CapReply")
    relay_physical_state()
    publish("BOOT_Ready", {generation: gen})
    start_timer(PORT_PROBE_INTERVAL, lambda: publish("EVT_PortProbe", {ports: []}))
```

```text
relay_physical_state():                                   // 4.5 节
    cap = asic.read("ASIC_STATE:INC_SWITCH_CAPABILITY")
    state.write("INC_SWITCH_CAPABILITY|switch", cap + {generation: gen})
    for p in asic.read_all("ASIC_STATE:INC_PORT:*"):
        ip = appl.read("INC_PORT_IP:" + p.id)
        state.write("INC_PORT|" + p.id, {mac: p.mac, ip: ip.ip, speed_bps: p.speed_bps,
                                         oper_state: p.oper_state, last_change_ts: now()})
```

```text
on_message("GRP_ApplWritten", msg):                       // 2.3.3 第 3 步
    objs = appl.read_many(msg.keys)
    err = check_dependencies(msg.gid, msg.category, objs) or check_capability(objs)   // 4.3 节
    if err: fail_batch(msg, err); return
    rows = decompose(msg.category, objs)                  // 4.2 节：返回按依赖排序的 ASIC 行
    asic.write_many(rows, oper_status=PENDING)
    for appl_key, asic_keys in rows.mapping.items():
        asic.write("ASIC_STATE:INC_MAP:" + appl_key, {asic_keys: asic_keys})
    inflight[(msg.gid, msg.category)] = (msg.xid, rows.keys)
    publish("GRP_AsicWritten", {gid: msg.gid, category: msg.category, keys: rows.keys})
```

```text
on_message("GRP_AsicDone", msg):                          // 2.3.3 第 5 步
    xid, keys = inflight.pop((msg.gid, msg.category))
    if msg.failed:
        rollback(msg.gid, msg.category, msg.succeeded)    // 4.3 节第 3 条：逆序删已装的行
        appl.update_many(appl_keys_of(msg.gid, msg.category), oper_status=FAILED, reason=msg.error)
        publish("EVT_Async", {type: CONTEXT_FAULT, gid: msg.gid, detail: msg.failed})
        publish("GRP_Done", {gid: msg.gid, category: msg.category, xid: xid,
                             ok: false, error: msg.error})
    else:
        appl.update_many(appl_keys_of(msg.gid, msg.category), oper_status=INSTALLED)
        publish("GRP_Done", {gid: msg.gid, category: msg.category, xid: xid, ok: true})
```

```text
decompose(category, objs):                                // 4.2 节，仅示 TBL
    rows = RowSet()
    for rule in objs:                                     // INC_LOOKUP_RULE
        ctx  = appl.read("INC_CONTEXT:" + rule.gid)
        call = get_or_ref(rows, "INC_CALL_PROFILE", h(rule.invocation, ctx.data_type),
                          {primitive: rule.invocation.primitive, operator: rule.invocation.operator,
                           data_type: ctx.data_type})
        cls  = ref(rows, "INC_CLASS_PROFILE", profile_id(ctx.mode, rule.class))
        rg   = get_or_ref(rows, "INC_REPLICATION_GROUP", h(sorted(rule.outs)), {members: rule.outs})
        pipe = pipe_for(ctx, rule) if ctx.mode == III else None
        bind = get_or_ref(rows, "INC_FLOW_BINDING", h(rule.gid, rule.ep, cls, pipe),
                          {context_id: rule.gid, endpoint_id: rule.ep,
                           class_profile_id: cls, pipe_id: pipe})
        rows.add("INC_FLOW_MATCH:" + rule.rule_id,
                 {sip: rule.match_tuple.sip, dip: rule.match_tuple.dip,
                 dest_qp: rule.match_tuple.dest_qp, opcode: rule.match_opcode,
                 priority: PRIORITY[rule.class],
                 call_profile_id: call, replication_group_id: rg,   // 出端点集合随调用
                 binding_id: bind})
        rows.map("INC_LOOKUP_RULE:%s:%s" % (rule.gid, rule.rule_id), rows.keys_added_for(rule))
    return rows.ordered()                                 // 共享行（含 BINDING）→ MATCH
```

```text
on_message("DEL_ApplDeleted", msg):                       // 2.3.4 第 3 步、4.4 节
    victims = []
    for appl_key in msg.keys:
        for k in asic.read("ASIC_STATE:INC_MAP:" + appl_key).asic_keys:
            if is_shared(k):
                if asic.decr(k, "ref_count") > 0: continue
            asic.update(k, oper_status=DELETE_PENDING); victims.append(k)
    inflight[(msg.gid, msg.category)] = (msg.xid, victims)
    publish("DEL_AsicDeleted", {gid: msg.gid, category: msg.category, keys: reverse_order(victims)})
```

```text
on_message("DEL_AsicDone", msg):                          // 2.3.4 第 4 步
    xid, victims = inflight.pop((msg.gid, msg.category))
    asic.delete_many(victims); asic.delete_many(map_keys_of(msg))
    publish("DEL_Done", {gid: msg.gid, category: msg.category, xid: xid,
                         ok: not msg.failed, error: msg.error})
```

```text
on_message("EVT_PortChanged", msg):                       // 2.3.1 第 5 步
    state.update("INC_PORT|" + msg.port_id, oper_state=msg.oper_state, last_change_ts=msg.ts)
    publish("EVT_PortStatus", {port_id: msg.port_id, oper_state: msg.oper_state})
```

```text
on_message("EVT_AsicFault", msg):                         // 4.5 节
    t = CONTEXT_FAULT if msg.type == CFG_FAIL else msg.type
    publish("EVT_Async", {type: t, gid: msg.gid, detail: msg.detail})
```

```text
on_message("CHK_Request", msg):                           // 2.3.5、4.6 节
    publish("CHK_AsicRead", {xid: msg.xid, filter: msg.filter})
    for chunk in wait_messages("CHK_AsicReply", xid=msg.xid):
        publish("CHK_Reply", {xid: msg.xid, objects: recompose(chunk.objects),
                              seq: chunk.seq, MORE: chunk.MORE})
```

### 6.4 AsicSync 框架

```text
on_message("BOOT_CapQuery", msg):                         // 5.3 节
    asic.write("ASIC_STATE:INC_SWITCH_CAPABILITY", sai.get_switch_inc_attrs())
    for port in sai.list_ports():
        asic.write("ASIC_STATE:INC_PORT:" + port.id, sai.get_port_attrs(port))
        sai.create_hostif(port)
    publish("BOOT_CapReply", {generation: msg.generation, ok: true})
```

```text
on_message("GRP_AsicWritten", msg):                       // 5.2 节
    ok, failed = [], []
    for k in msg.keys:                                    // 已按依赖排序
        row = asic.read(k)
        rc, oid = sai.create(object_type_of(k), to_sai_attrs(row, resolve_oids=asic))
        if rc == SAI_STATUS_SUCCESS: asic.update(k, oper_status=INSTALLED, sai_oid=oid); ok.append(k)
        else: asic.update(k, oper_status=FAILED, reason=rc); failed.append((k, rc)); break
    if failed:
        publish("EVT_AsicFault", {type: CFG_FAIL, gid: msg.gid, key: failed[0][0],
                                  sai_status: failed[0][1]})
    publish("GRP_AsicDone", {gid: msg.gid, category: msg.category, succeeded: ok, failed: failed})
```

```text
on_message("DEL_AsicDeleted", msg):
    ok, failed = [], []
    for k in msg.keys:
        rc = sai.remove(object_type_of(k), asic.read(k).sai_oid)
        (ok if rc == SAI_STATUS_SUCCESS else failed).append(k)
        asic.update(k, oper_status=DELETED if rc == SAI_STATUS_SUCCESS else FAILED)
    publish("DEL_AsicDone", {gid: msg.gid, category: msg.category, succeeded: ok, failed: failed})
```

```text
on_message("EVT_PortProbe", msg):
    for port in (msg.ports or sai.list_ports()):
        st = sai.get_port_attr(port, OPER_STATUS)
        if st != asic.read("ASIC_STATE:INC_PORT:" + port.id).oper_state:
            asic.update("ASIC_STATE:INC_PORT:" + port.id, oper_state=st)
            publish("EVT_PortChanged", {port_id: port.id, oper_state: st, ts: now()})
```

```text
on_message("CHK_AsicRead", msg):
    for seq, chunk in enumerate(chunks(sai.dump_inc_objects(msg.filter), READBACK_CHUNK)):
        publish("CHK_AsicReply", {xid: msg.xid, objects: chunk, seq: seq, MORE: not last(chunk)})
```

### 6.5 参数与默认值

| 参数 | 缺省 | 说明 |
| --- | --- | --- |
| ECHO_INTERVAL | 1 s | 与 IncManager 的心跳周期（集群册第 9 节） |
| ECHO_FAIL_MULT | 3 | 连续失败判失联并重连 |
| CAP_READY_TIMEOUT | 10 s | BOOT_Ready 之前 CapabilityRequest 的最长等待 |
| PORT_PROBE_INTERVAL | 1 s | EVT_PortProbe 周期（改用 SAI 端口状态回调时可关闭） |
| RULE_APPLY_TIMEOUT | 5 s | 一条RuleBatch 从写入 APPL_DB 到 GRP_Done 的超时 |
| SRAM_ALERT_THRESHOLD | 90 % | 触发RESOURCE_ALERT |
| READBACK_CHUNK | 512 对象 | 读回分片大小 |
| sram_min_rb_bytes | 芯片决定 | 资源块对齐粒度，随能力上报 |

### 6.6 可靠性、重启与安全

- 配置失败：批内原子、逆序回滚、错误码映射（SAI_STATUS_INSUFFICIENT_RESOURCES → RESOURCE_EXHAUSTED、SAI_STATUS_INVALID_PARAMETER → BAD_ACTION / BAD_MATCH、SAI_STATUS_ITEM_NOT_FOUND → CONTEXT_NOT_FOUND），见 4.3 节；

- IncAgent 重启（warm）：芯片上已装的 INC 对象与 SRAM 内容保留，数据面流量不断（fail-secure，集群册 6.2 节）；三个库在 Redis 中保留；重启后 IncOrch 按 6.1 节扫描 PENDING / DELETE_PENDING 续做，AsicSync 用 sai_oid 幂等去重；OpenINC 客户端重连后 IncManager 会发起一次 ReadState 核对（集群册 7.3.3 节）；

- Redis 重启：三个库丢失则视为冷启动：AsicSync 读回芯片重建 ASIC_DB，APPL_DB 由 IncManager 重发（它的 INC_DB 是权威）；

- 安全：Redis 只绑定容器内网络；SAI / SDK 调用仅限 AsicSync；外部配置只经 OpenINC 的 TLS 信道进入；APPL_DB 意图字段唯一写者为 OpenINC 客户端，防止本机与 IncManager 视图分叉；

- 多租户：INC_CONTEXT 携带 tenant_id / job_id（随 ContextMod 下发）；IncOrch MUST NOT 让同一资源块在未释放前绑定到不同租户的上下文；EVT_Async MUST NOT 跨租户泄露 gid。

## 7 与其他两册的接口

| 对端 | 接口面 | 本册的角色 |
| --- | --- | --- |
| 《控制平面-集群》 | OpenINC 协议（Hello / Echo / CapabilityRequest / EmitLldp / ApplyRules / ReadState / AsyncEvent）；RuleBatch 四类别；配置状态对象（2.3.3 节） | 本册是 IncAgent 的实现规范：RuleBatch 在本机的落库形态、能力与事件的产生方式；APPL_DB 直接复用该册的配置状态数据结构 |
| 《概况和数据平面》 | 查询表统一结构（3.2 节）、各模式的模块流水线（6.1 / 7.1 节）、参数约束（6.8 / 7.9 节） | 本册的ASIC_DB 小表是查询表的一种存储分解，动作链对应模块流水线 |
| SONiC / SAI | STATE_DB / APPL_DB / ASIC_DB 三库与 Redis Pub/Sub；SAI experimental 扩展的对象模型 | 本册复用三库分工，INC 对象以 SAI experimental 扩展形式假设（5.1 节） |

配置链路（与集群册第 10 节衔接）：

```mermaid
flowchart LR
    M[IncManager] -->|CRT_SwitchCfg| OS[OpenINC server]
    OS -->|ApplyRules — RuleBatch| OC[OpenINC client]
    OC -->|write| AP[(APPL_DB)]
    AP -->|GRP_ApplWritten| O[IncOrch]
    O -->|write| AS[(ASIC_DB)]
    AS -->|GRP_AsicWritten| S[AsicSync]
    S -->|SAI| E[IncEngine]
```

## 8 参考文献

1. 《控制平面-集群》v1.2（本文档族）—— 体系结构方法论、状态与消息定义、OpenINC 协议、RuleBatch。

2. 《概况和数据平面》v1.2（本文档族）—— 查询表语义、模块流水线、参数约束。

3. SONiC（Software for Open Networking in the Cloud）。

4. Switch Abstraction Interface（SAI，OCP）。

5. EPIC: Abstraction and Polymorphism of In-Network Collectives on Ethernet（ACM SIGCOMM'26）。
