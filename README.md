# 鸭鸭 V1.0

面向中文词句的辅助押韵工具。输入一段文字，指定韵脚和几押。鸭鸭检索词库；接入模型后，会给出可选改写、逐音节对照和表达取舍。原有段落中只替换指定的一行。

## 本地运行

鸭鸭是一个中文说唱辅助应用，支持查韵、单句改写和四行编排。下面的命令从仓库根目录运行。

解压后在项目目录打开 PowerShell，使用 Python 3.10 或更新版本。

```powershell
py -m pip install -r requirements.txt
py -m yaya
```

打开 http://127.0.0.1:8765 。Linux/macOS 将命令里的 `py` 换成 `python3`。也可用 `python3 -m uvicorn yaya.main:app --port 8765`。

Milvus 集合可用时，不配置生成模型也可以查韵。例如指定目标“开场”，选择双押和同韵部，尝试“海港、麦浪、赛场”等候选。点击词条显示逐音节解释。编辑 `yaya/data/words.tsv` 后重新运行词组入库脚本，候选才会更新。

生成接口为 SSE 流式（`POST /api/generate`）：先按阶段推送状态，最后以 `done` 事件返回完整会话状态。其余接口仍为普通 JSON。

独立查韵用 `POST /api/rhyme/search`。例如发送 `{"target":"星光","size":2,"mode":"strict","context":"冬夜 离别","limit":10}`，返回韵键、词条、逐音节对照和检索来源。可以省略 `context`，只按韵键找词。生成流程使用同一个 `rhyme_search` 工具。

网页上的「四行编排」支持 ABAB 和 AABB。每个韵组第一次出现的行确定韵脚；其余行匹配该组。单行可以用 `｜` 标记分段，系统会展示已匹配的句内韵脚。填写 BPM 可按每行四拍估算小节时长和中文音节密度，供试唱参考。

四行编排使用 SSE 接口 `POST /api/verse`，请求包含 `text`（四行）、`scheme`、`size`、`mode`，可选 `bpm` 和 `intent`。工具先查候选韵脚并逐行检查，接入模型后还会评审整段，并按问题只重写可修改的行，最多回改两轮。最终 `done` 事件带当前稿、验韵证据、试唱估算和回改记录。没有模型时返回草稿分析和词库候选。

## 接入模型

模型连接集中在 `config/model/profiles.json`。每个 profile 可设置 API 地址、模型名、推理档位、温度、超时和 JSON 输出；`embedding` 设定可选向量模型。普通启动选择 `active_profile`，也可以通过 `YAYA_MODEL_PROFILE` 指定。原有 `YAYA_LLM_*` 和 `YAYA_EMBEDDING_*` 环境变量仍可覆盖对应设置。密钥从环境变量或启动器获取。

已经为 Claude Code 配置 DeepSeek 时，可从项目目录运行 `python -m scripts.run_deepseek --port 8766`。这个启动器选择 `deepseek` profile，优先使用 `DEEPSEEK_API_KEY`，否则复用 Claude Code 中指向官方 DeepSeek 的密钥。默认模型为 `deepseek-v4-pro`，可在 profile 中调整；单次启动可用 `--effort none|low|high|max` 覆盖推理档位。

在运行程序的同一个 PowerShell 窗口配置。填写支持 Chat Completions 的服务地址和模型名，地址填到 API 前缀（例如本地服务的 `/v1`）。仅在服务要求密钥时设置密钥。

```powershell
$env:YAYA_LLM_URL = "http://127.0.0.1:11434/v1"
$env:YAYA_LLM_MODEL = "填写已安装或可调用的模型名称"
py -m yaya
```

如果模型在本地运行，原文、创作上下文和本次召回的个人素材由本地模型处理。配置远程模型时，这些数据会随请求发给该服务。页面默认关闭个人素材召回。

## 工作台参数与前端

单句和四行的默认押数、韵式、BPM 范围、回改轮数、候选数量及文本上限集中在 `config/parameters/workspace.json`。修改后重启后端，网页会从 `GET /api/workspace` 读取表单默认值和模型状态。

Vue 组件位于 `frontend/src/components/`，主题样式在 `frontend/src/styles.css`。如需改页面，在项目根目录运行：

```sh
npm --prefix frontend ci
npm --prefix frontend run build
```

静态资源生成到 `yaya/web/`，由 FastAPI 直接提供。已有构建时，运行 Yaya 只需要 Python。

## 搜索与记忆

- 在页面填写搜索词，并配置 `YAYA_SEARCH_URL` 为支持 JSON 输出的 SearXNG 服务根地址，即可查找梗与典故的摘要、来源链接。只有填写的搜索词会发送给搜索服务。
- 会话按会话 ID 保存在 SQLite。当前约束、候选、选中稿与最多十条采用记录结构化存储。页面刷新可恢复；个人素材仅在用户主动保存时入库。
- 可选 Redis。先安装 `requirements-redis.txt`，再设置 `YAYA_REDIS_URL`，例如 `redis://localhost:6379/0`。缓存保留 24 小时，SQLite 仍保存会话。模型输入由应用按需组装，当前版本不拼接全量聊天历史。
- 默认是单人、本机服务。SQLite 文件默认位于运行目录，可用 `YAYA_DB` 指定路径。

## 押韵数据

- `yaya/data/words.tsv`：手工词库（词 + 标签），用于构建 Milvus 词组集合。
- `yaya/data/chars.tsv`：3500 常用字（《通用规范汉字表》一级字）的拼音标注表，七列：字 / 拼音 / 声调 / 声母 / 韵母 / 韵头-韵腹-韵尾 / 例词。多音字每读音一行；声调取原调（一、不的连读变调不单列，记在例词的实际声调里）；韵母用 `v` 表 `ü`。
- `yaya/data/finals.tsv`：37 个韵母的「韵头-韵腹-韵尾」拆解表。
- 运行 `python scripts/build_chars.py` 重新生成 chars.tsv / finals.tsv（离线，基于 pypinyin 内置数据与 `scripts/level-1.txt` 的一级字表）。

## 押韵与生成规则

- 严格模式逐音节比较韵母。同韵部模式使用项目内的简化分组，允许近押。声调显示在证据中，当前不参与匹配。相同字尾不列为候选。
- 常用字发音以 `data/chars.tsv` 的标注为准，未覆盖的字回退到分词发音库按上下文推断；专有名词和多音字仍可能误判。
- 整句候选经程序验证押韵、修改边界和禁用词，再由模型检查内容和自然度。内容评分是模型判断；评审出错时页面会提示人工核对。
- 本版本使用现成模型接口，押韵数据用于检索和校验。词库规模、发音规则、创作质量都可按真实失败案例继续迭代。

## Milvus 韵脚检索

单押查字音和词组集合，双押和三押查词组集合。默认地址为 `http://127.0.0.1:19530`，集合名在 `config/milvus/retrieval.json`。已有本地容器可以用 `docker compose -p yaya-char-store -f config/milvus/compose.yaml start` 恢复。服务不可用时检索会提示错误。

服务和入库脚本都支持环境变量覆盖：

- `YAYA_MILVUS_URL`：Milvus REST 地址，例如 `http://127.0.0.1:19530`。需要认证时设置 `YAYA_MILVUS_TOKEN`。
- `YAYA_MILVUS_COLLECTION`：集合名，默认 `yaya_rhymes`。
- `YAYA_MILVUS_CHARACTER_COLLECTION`：字音集合，默认 `yaya_char_readings_bge_small_zh_v1_5`。
- `YAYA_EMBEDDING_URL`：文本向量服务的完整 embeddings 接口地址。设置 `YAYA_EMBEDDING_MODEL`，需要认证时设置 `YAYA_EMBEDDING_KEY`。入库和查询使用同一个向量模型。

首次从仓库初始化检索时，按顺序生成字音 chunk、嵌入字音、导入字音和词组。第一次加载 BGE 会下载本地模型缓存。
```bash
docker compose -p yaya-char-store -f config/milvus/compose.yaml up -d
python -m pip install -r requirements-embedding.txt
python -m scripts.build_char_chunks
python -m scripts.embed_char_chunks --cache-dir .model-cache/fastembed
python -m scripts.import_char_vectors
python -m scripts.index_rhymes
```

字音通过 `python -m scripts.import_char_vectors` 导入。词组通过 `python -m scripts.index_rhymes` 导入，包含一至三押的韵键、末尾汉字和词条向量。重复入库会更新同名词条；删除词条或更换向量模型时，用新的集合名重建。使用远程向量服务时，入库文本和检索上下文会发送给该服务。

当前默认检索的两套集合都用 `BAAI/bge-small-zh-v1.5`。本地向量运行依赖可用 `python -m pip install -r requirements-embedding.txt` 安装，模型缓存目录取自 `config/model/profiles.json`。有上下文时先按韵键过滤，再按向量相似度排序；没有上下文或向量暂不可用时，在 Milvus 按字段查询。

## 本地运行轨迹

Yaya 的生成文件和验证报告默认保存在项目内的 `yaya/outputs/`，其中字音 chunk、向量和入库回执归入 `yaya/outputs/char-chunks/`。

单句生成、四行编排和独立查韵会把运行事件追加到 `yaya/outputs/trace.jsonl`。可用 `YAYA_TRACE_PATH` 覆盖路径。原有 `yaya/outputs/char-chunks/trace.jsonl` 记录字音加工与入库。运行事件包含韵键、集合、候选数、余弦分数、耗时和处理状态。

被记录的请求返回 `X-Trace-Id`。用 `GET /api/traces?trace_id=<id>&limit=30` 查单次轨迹，省略 ID 则看近期事件。Postman 合集在 `postman/collections/yaya-trace.postman_collection.json`，可通过本地 Collection Runner 依次执行双押探针和轨迹回读。

## 目录结构

```
├── yaya/
│   ├── api/                # API 路由层（HTTP 请求、SSE 流式响应）
│   ├── core/               # 核心配置与领域逻辑
│   │   ├── orchestrator/   # 编排引擎（生成/评审、四行编排）
│   │   ├── tools/          # 工具注册与实现（含 Milvus 后端）
│   │   ├── memory/         # 记忆管理（短期会话 / 长期素材）
│   │   ├── skills/         # 技能定义与加载
│   │   ├── prompts/        # 提示词模板与组装
│   │   ├── flow.py         # 试唱节奏与分句分析
│   │   └── rhyme.py        # 尾韵规则、字表发音与词库索引
│   ├── models/             # 数据库模型（SQLModel）
│   ├── schemas/            # 数据校验模式（Pydantic）
│   ├── services/           # 业务逻辑层
│   ├── web/                # 前端页面
│   └── data/               # words.tsv / chars.tsv / finals.tsv
├── scripts/                # build_chars / index_rhymes / run_deepseek
├── evals/                  # 评估框架
├── hooks/                  # 生命周期钩子（治理与安全检查）
├── tests/                  # 单元与集成测试
└── docker-compose.yml      # Milvus standalone（etcd/minio/milvus）
```

## 测试与评估

```powershell
py -m pip install -r requirements-dev.txt
py -m pytest
py -m evals.run
```
