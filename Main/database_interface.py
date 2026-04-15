# database_interface.py
import os
import json
import sys
import requests
from abc import ABC, abstractmethod
from pymatgen.core import Structure
import pull

#==========配置文件路径==========
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(__file__)

CONFIG_FILE = os.path.join(BASE_DIR, "config.json")

#Materiae API 基础地址
MATERIAE_BASE_URL = "https://cmpdc.iphy.ac.cn/materiae/api"

def get_materiae_api_key():
    """从配置文件中读取 Materiae API Key"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get('materiae_api_key')
        except:
            return None
    return None

def save_materiae_api_key(api_key):
    """保存 Materiae API Key 到配置文件"""
    config = {}
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
    config['materiae_api_key'] = api_key
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=4)


class BaseDatabase(ABC):
    """数据库接口的抽象基类"""
    @abstractmethod
    def search(self, chemsys=None, elements=None, limit=50):
        """搜索材料，返回标准格式的列表"""
        pass

    @abstractmethod
    def get_structure(self, material_id):
        """根据材料ID获取 pymatgen Structure 对象"""
        pass


class MaterialsProjectDB(BaseDatabase):
    """Materials Project 数据库适配器"""
    def search(self, chemsys=None, elements=None, limit=50):
        return pull.search_materials(chemsys=chemsys, elements=elements, limit=limit)

    def get_structure(self, material_id):
        # Materials Project 的搜索函数已返回结构，此处可留空或通过 API 单独获取
        pass


class MateriaeDB(BaseDatabase):
    """Materiae 数据库适配器"""
    def __init__(self):
        self.api_key = get_materiae_api_key()
        if not self.api_key:
            raise ValueError("未设置 Materiae API Key，请先在设置中配置。")

    def _make_request(self, endpoint, params=None):
        """发送 API 请求"""
        url = f"{MATERIAE_BASE_URL}/{endpoint}"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        response = requests.get(url, params=params, headers=headers, timeout=30)
        response.raise_for_status()
        return response.json()

    def search(self, chemsys=None, elements=None, limit=50):
        """
        搜索 Materiae 数据库。
        API 文档：https://cmpdc.iphy.ac.cn/materiae/doc/collection
        """
        params = {'limit': limit}
        if chemsys:
            # Materiae 使用 formula 参数
            params['formula'] = chemsys.replace('-', '')
        elif elements:
            # 忽略顺序的元素列表
            params['elements[no_order]'] = ','.join(elements)
        else:
            raise ValueError("请提供化学式系统或元素列表")

        data = self._make_request('materials', params)
        results = []
        for item in data.get('materials', []):
            results.append({
                "material_id": item['material_id'],
                "formula": item['formula'],
                "formation_energy_per_atom": None,
                "band_gap": None,
                "source": "materiae"
            })
        return results

    def get_structure(self, material_id):
        """获取指定材料的结构，返回 pymatgen Structure 对象"""
        params = {'fields': 'structure'}
        data = self._make_request(f'materials/{material_id}', params)
        # Materiae 返回的结构数据为 dict 格式，可直接由 pymatgen 解析
        return Structure.from_dict(data['structure'])