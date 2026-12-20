# 调用串与数值抽象域对过程间分析精度和开销的影响

本仓库提供 FDULang 过程间分析实验的代码、固定输入、逐位置告警、计时记录和复现步骤。对应论文 v4 和 v4.1，两版共用同一批数据。本文比较加深调用串与切换数值域各自消除的误报，并考察只保留一个调用点时，调用点的选择如何影响精度和开销。

| 实验阶段 | 输入与配置 | 复核范围 |
|---|---|---|
| 第一阶段 | 46 个课程程序和 18 个原型，区间域与八边形域各配 K0、K1、K2 | 384 组，84 个检查位置，24 轮计时 |
| 第二阶段 | 增加 36 个可达性不变的改写程序和 4 个规模样例，加入 K3 与 S1 | 1040 组，124 个检查位置，20 轮计时 |

第二阶段含第一阶段的 384 组，新增 656 组。两次独立构建分别保留原始计时。全部 41 个可达位置在所测配置下均被报告。这个结果仅适用于给定测试集。

## 快速复核归档

在仓库根目录执行以下命令。仅需 Python 3.9 或更高版本，无需网络、编译器或课程仓库。

~~~sh
python3 -B check.py
~~~

该命令校验 SHA256SUMS、两阶段主测与复跑的一致性、重叠配置的告警与工作量，以及论文表 2 的 22 个位置。它不执行分析器。详细结果见 [逐位置分类](report_v4/common_sites.csv)、[第一阶段汇总](results/measured/summary.csv)、[第二阶段汇总](results/extension/summary.csv) 和 [策略配对计时](results/extension/paired.csv)。

## 从源码复现实验

需要 Git、Python 3.9+、CMake 3.16+（含 CTest）、C++17 编译器和单配置构建工具。实验使用 macOS、Unix Makefiles 和 POSIX shell，具体版本见 [环境记录](results/measured/environment.json)。确保工具在 PATH 中。脚本不安装任何软件。

**首次运行，允许读取公开课程仓库。** 下列命令只在缺少底本时通过 Git 从[课程上游](https://github.com/SetsunaChyan/fdupa-lab-2026)取回源代码，使用固定提交 c152d976246c949ab971073d4fdf168d60faf019，不需要个人凭据。

~~~sh
sh run.sh --fetch
~~~

**已有课程仓库，离线运行。** 可指定包含该提交的本地 Git 工作树。脚本只读固定提交，不使用未提交的工作区文件。

~~~sh
FDULANG_REPO=/path/to/fdupa-lab-2026 sh run.sh
~~~

底本已准备好时可直接运行。未指定路径时，脚本也会在本目录、上一级和上两级查找名为 fdupa-lab-2026 的本地 Git 工作树。

~~~sh
sh run.sh
~~~

1. [prepare.py](prepare.py) 读取固定提交，应用 [labs](labs/) 中三个 Lab 实现的行级增量，并按 [来源清单](baseline/provenance.json) 逐一校验 115 个文件。生成目录 vendor/fdulang/ 不进入版本库。增量采用 diff -n 格式，a 表示在原文件指定行后添加，d 表示从指定行开始删除。还原不依赖外部补丁工具。
2. [run.sh](run.sh) 构建 Release 版本并执行 85 项过程间单元测试和 8 组 Lab3 检查。二者部分重叠，不计入精度样本。接着执行两个阶段的固定实验，核对告警与计数。没有随机生成输入或自动搜索过程。
3. 构建目录为 tmp/build/。新记录位于 runs/ 下的独立时间戳目录，最后一行给出路径。成功时输出 “New baseline and extension verified”。已有 results/ 保持不变。超限、构建或测试失败时请依据日志处理，不能将失败视作无告警。

如需只复核课程参考结果、历史告警及全部原始记录，先准备底本，再执行核验。已有底本时可跳过第一行。离线时去掉 --fetch 并设置 FDULANG_REPO 即可。

~~~sh
python3 -B prepare.py --fetch
python3 -B verify_all.py
~~~

要单独复核一次新运行，可将运行末行打印的目录作为 verify_all.py 的参数。预期告警、上下文数及出队次数一致。跨机器、编译器及不同运行间的耗时允许波动。若更换了构建环境，请在新目录开始，避免使用旧 CMake 缓存。

## 研究设计与结果定位

- [第一阶段设计](DESIGN.md) 和 [来源与实测摘要](BASELINE.md) 区分原 Lab3 课程实现、历史精度记录及新增对照。46 个课程程序随固定底本恢复，18 个原型见 [cases](cases/)。
- [第二阶段设计](extension/PLAN.md) 包含增加临时变量、增加不可达调用点、延长转发链和改变外层调用点数的实验。[固定输入清单](extension/manifest.json) 与 [生成规则](extension/spec.py) 供逐项核对。
- 常规策略 K0 至 K3 保留最近的 0 至 3 个调用点。S1 在目标只有一个静态入调用点时沿用旧键，否则更新为当前调用点。[构建规则](extension/selective.cmake) 仅在构建目录生成选择性版本。S1 从独立库入口测量，常规策略另做了 832 组命令行交叉检查。

| 论文位置 | 数据或实现 |
|---|---|
| 图 1、图 2、图 3 | 前两图为几何及调用键示意。图 3 直接排版 [原型源码](cases/u2_s4_d2.fdulang)。 |
| 图 4、表 1、表 2 | [第一阶段逐位置记录](results/measured/sites.csv)、[共同基线分类脚本](report_v4/common.py) |
| 表 3 | [第二阶段误报数](results/extension/summary.csv) 和 [配对改写明细](report/matched.csv) |
| 表 4、表 5、图 5 | [第一阶段原始批次](results/measured/timing.csv)、[单例计时](results/measured/timing_summary.csv) 与 [配对差](report/paired.csv) |
| 表 6、图 6 | [第二阶段主测](results/extension/paired.csv) 和 [独立复跑](results/extension_replay/paired.csv)。表 6 比较 S1 与 K3，图 6 比较 S1 与 K1。 |

在式（3）的共同基线 I0 下，原型集 12 个误报位置中，单独使用 I2 或 O0 均能排除的有 2 处，必须联合使用 O2 的有 2 处。式（4）分别比较 I0 到 I2 和 O0 到 O2 的边际收益，也有 2 处重合，但对应程序不同。参见 [逐位置数据](report_v4/common_sites.csv)。

## 复核单例与重建图表

构建后，可对照两种等价的条件写法。八边形域和 K3 下，直接检查两个变量之和时排除 A1，先赋给临时变量再检查时误报 A1。

~~~sh
BIN=tmp/build/vendor/fdulang/fdulang
"$BIN" analyze cases/u2_s2_d2.fdulang --mode inter --domain octagon --k 3 --json
"$BIN" analyze extension/cases/temporary_u2_s2_d2.fdulang --mode inter --domain octagon --k 3 --json
~~~

以下步骤复算表 2、改写配对和五幅矢量图。仅最后一行需要 ReportLab，制图实测版本 4.5.1。

~~~sh
python3 -B report_v4/common.py tmp/rebuilt
cmp tmp/rebuilt/common_sites.csv report_v4/common_sites.csv
cmp tmp/rebuilt/common_rows.tex report_v4/common_rows.tex
python3 -B report/pairs.py > tmp/rebuilt/matched.csv
cmp tmp/rebuilt/matched.csv report/matched.csv
python3 -B report_v4/charts.py tmp/rebuilt
~~~

## 来源与边界

课程框架及其测试的来源与版本见上文。仓库保留三个 Lab 的实现增量、实验扩展和实测数据。增量中可读到解答逻辑。使用课程材料时请遵守相应的课程与使用要求。

选择性传递上下文的讨论参考 [Jeon 等，2018](https://doi.org/10.1145/3276510) 与 [Li 等，2018](https://doi.org/10.1145/3276511)。本实验没有实现两篇论文的学习或值流选择算法。计时仅覆盖求解与简单计数，排除解析和建图。S1 的静态计数扫描计入求解时间。未锁频或绑核，重复轮次不能当作独立程序样本。
