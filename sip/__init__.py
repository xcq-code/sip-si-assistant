"""sip —— 叠层与阻抗规划助手（Stackup & Impedance Planner）。

本地纯 Python（numpy 必需，scipy 可选：有则稀疏直接解）实现：
- 闭式解析引擎：Hammerstad-Jensen 微带 / Cohn 带状线与耦合带状线 / 共面波导
- 二维准静态场求解引擎：有限体积 + 稀疏直接解/CG，含成品铜厚、蚀刻梯形、共形防焊
- 嘉立创标准叠层库与真实工艺参数
- 差分阻抗（奇偶模，含反解）、DDR 等长与拓扑（含蛇形补偿）、过孔残桩与背钻、规则表导出
- 眼图抖动分解（DJ/RJ/TJ、浴盆）、Touchstone 导出、IBIS-lite（Ramp/C_comp/封装 RLC）
"""

__version__ = "1.5.0"

from .core import Dielectric, Section, Trace  # noqa: F401
from . import jlc, engine, fdm  # noqa: F401

