# Rinfall StarRail Tools (RST)

一个面向《崩坏：星穹铁道》的轻量、高效日常任务自动化工具。

---

## 🌟 特性

- **极简纯粹**：纯 Python 3.12+ 架构，无臃肿的跨语言通信与多进程中转。
- **视觉定位与结果验证**：每帧复用一次 OCR，按区域识别页面、任务卡与按钮，领取后检查活跃度变化。
- **有界运行**：登录点击有次数上限，各页面等待有超时；失焦停止输入，退出通过游戏菜单完成。
- **已实测的日常链路**：启动游戏 → 使用已保存的登录态进入大世界 → 领取每日实训任务 → 正常退出。体力和副本模块仍保留，本次未验证。

---

## 📁 目录结构

```text
rinfall-starrail-tools/
├── config.yaml                     # 用户配置文件
├── pyproject.toml                  # 依赖与打包配置
├── main.py                         # 程序入口
├── docs/
│   └── TECHNICAL_DESIGN.md         # 详细技术方案设计书
├── src/
│   └── starrail_tools/             # 核心源码包
└── resources/                      # 图标模板与掩码资源
```

---

## 🚀 快速开始

### 1. 环境准备
确保已安装 Python 3.12 及以上版本：
```bash
python --version
```

安装项目依赖：
```bash
pip install -e .
```

### 2. 配置修改
复制并编辑 `config.yaml`，填入你的游戏路径、目标副本与刷取偏好。

### 3. 运行
在终端中执行：
```bash
python main.py
```

### 按素材和次数刷取

素材名可以是掉落、套装或关卡名。使用 `--preview` 可以核验关卡及首批消耗后返回。完整分类、掉落目录和选择规则见[素材说明](docs/materials.md)。

```powershell
python main.py --task material --material 沉沦黑曜 --count 3
python main.py --task material --material 无穷假身的遗恨 --count all
python main.py --task material --material 太空封印站 --count 2 --preview
python main.py --task assignment
```

`assignment` 优先收取累计的委托奖励，有空槽且无奖励可收时尝试新增一项。程序返回每日实训后，只领取可见的委托任务奖励，并验证活跃度增量。这两个任务默认正常关闭游戏。

在当前培养目标的推荐列表中刷一次双倍位面饰品，可运行：

```powershell
python main.py --task double-ornament
```

需要游戏保留自动战斗状态和可用的差分宇宙存档。程序检查推荐行的双倍标记、活动剩余次数和可用开拓力，把批次数调到 1，核对消耗为 40 后开始挑战。结算页须显示成功并消耗一次双倍次数，随后程序退出关卡并关闭游戏。

只运行“启动 → 登录 → 领取一个每日实训任务 → 正常退出游戏”：

```powershell
python main.py --task daily --reward-target login --post-action close_game
```

登录奖励已领取时，可明确选择其他已完成的任务：

```powershell
python main.py --task daily --reward-target any --max-claims 1 --post-action close_game
```

`--reward-target` 也支持任务标题片段，如 `累计消灭20个敌人`。只点击已完成任务的“领取”，用活跃度增量验证结果；没有可领取目标时返回失败并保留现场。这个流程不会执行战斗或消耗开拓力，也不会领取上方的活跃度宝箱。

程序通过 UAC 请求管理员权限，以匹配游戏的输入权限。运行时保持桌面解锁、游戏在前台；切走应用时停止输入。按住 `Pause` 键或将鼠标移至屏幕左上角可中止。登录限时120秒、标题页最多点击3次，页面等待通常12秒，领取验证8秒；不通过反复点击掩盖异常。

截图、OCR、领取前后数值和最终退出结果保存在 `logs/runs/<时间>/`，其中 `result.json` 是最终结果。程序返回真实任务退出码。离线回归检查：

```powershell
python -m unittest discover -s tests -v
```

---

## ⚠️ 免责声明与致谢 (Disclaimer & Acknowledgements)

1. **项目目的**：本项目仅供 Python 编程、计算机视觉与自动化控制技术的学习、交流与研究使用，不得用于任何商业盈利目的或违规用途。
2. **遵守游戏协议**：使用本项目产生的一切后果（包括但不限于账号异常等）由使用者自行承担，请严格遵守游戏官方相关用户协议。
3. **开源致谢**：
   - 本项目在架构演进、业务梳理及逻辑设计过程中，参考并借鉴了开源社区优秀项目 [StarRailAssistant (SRA)](https://github.com/Shasnow/StarRailAssistant) 的开源代码与设计思路。
   - 在此对相关开源项目的原作者和贡献者们致以诚挚的感谢！
