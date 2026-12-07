"""sip —— 叠层与阻抗规划助手（Stackup & Impedance Planner）。

本地纯 Python（numpy）实现：
- 闭式解析引擎：Hammerstad-Jensen 微带 / Cohn 带状线与耦合带状线 / 共面波导
- 二维准静态场求解引擎：有限体积 + 共轭梯度，含成品铜厚、蚀刻梯形、共形防焊
- 嘉立创标准叠层库与真实工艺参数
"""

__version__ = "0.9.0"

from .core import Dielectric, Section, Trace  # noqa: F401
from . import jlc, engine, fdm  # noqa: F401
