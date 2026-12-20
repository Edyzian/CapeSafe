"""Run with the Python from this edition. Uses no external data directories."""
from pathlib import Path
import os,sys
root=Path(__file__).resolve().parent
app=root/'app'
os.chdir(app)
sys.path.insert(0,str(app))
os.environ["CAPESAFE_THEME"]=(app/"ui/theme.txt").read_text("utf8").strip()
from streamlit.testing.v1 import AppTest
from ui.page_route import PRESET_ROUTES, _box_center
from ui.theme import THEME_SESSION_KEY, get_theme

import numpy as np

def verify(at,key,charts=0):
    assert not at.exception and not at.error, (key, [x.message for x in at.exception],[x.value for x in at.error])
    assert len(at.get('plotly_chart'))>=charts, key
    print("PASS", key,len(at.get('plotly_chart')),flush=True)
def start(page,charts,**params):
    at=AppTest.from_file(str(app/'app.py'),default_timeout=150)
    at.query_params.update(dict(page=page,**params))
    at.run()
    verify(at,page,charts)
    return at

def theme_toggle(at,key,charts=0,**checks):
    """右上角按钮：Abyss → Aegean → Abyss；每步验证无异常、图表数、主题状态与 URL。"""
    assert at.session_state[THEME_SESSION_KEY]=='abyss', (key, at.session_state[THEME_SESSION_KEY])
    label=at.button(key='theme_switch_btn').label
    assert label.startswith('切换到 Aegean'), (key,label)
    at.button(key='theme_switch_btn').click().run()
    verify(at,key+' / Aegean',charts)
    assert at.session_state[THEME_SESSION_KEY]=='aegean', key
    assert dict(at.query_params).get('theme')=='aegean', key
    assert at.button(key='theme_switch_btn').label.startswith('切换到 Abyss'), key
    for name,expected in checks.items():
        assert at.selectbox(key=name).value==expected, (key,name)
    at.button(key='theme_switch_btn').click().run()
    verify(at,key+' / Abyss',charts)
    assert at.session_state[THEME_SESSION_KEY]=='abyss', key
    assert dict(at.query_params).get('theme')=='abyss', key
    assert at.button(key='theme_switch_btn').label.startswith('切换到 Aegean'), key

print('default theme:',get_theme()['key'],flush=True)
assert _box_center({"selection":{"box":[{"x":[19.,20.],"y":[-36.,-35.]}]}})==(19.5,-35.5)
assert _box_center({}) is None
at=start('route',3)
assert at.session_state[THEME_SESSION_KEY]=='abyss'
assert at.segmented_control(key='route_method').value=='smooth'
assert len(at.get('download_button'))==1
for m in ['great_circle','encounter','smooth']:
    at.segmented_control(key='route_method').set_value(m).run()
    assert at.segmented_control(key='route_method').value==m
    verify(at,m,3)
at.segmented_control(key='route_layer').set_value('波高与波向').run()
verify(at,'waves',3)
at.selectbox(key='route_preset').select(list(PRESET_ROUTES)[1]).run()
verify(at,'waypoints',3)
at.segmented_control(key='route_stat').set_value('max').run()
at.slider(key='route_speed').set_value(18.).run()
at.segmented_control(key='route_method').set_value('encounter').run()
assert at.selectbox(key='route_preset').value==list(PRESET_ROUTES)[1]
assert at.slider(key='route_speed').value==18.
assert at.segmented_control(key='route_stat').value=='max'
verify(at,'state',3)
theme_toggle(at,'route',3,route_preset=list(PRESET_ROUTES)[1])
assert at.segmented_control(key='route_stat').value=='max'
assert at.segmented_control(key='route_method').value=='encounter'
assert at.slider(key='route_speed').value==18.
at=start('route',3,stat='p95')
assert at.segmented_control(key='route_stat').value=='p95'
# v7.3 框选修复：拖框触发的 rerun 开始就消费 session_state 中的选择，单次框选即加入
at=start('route',3)
at.session_state['route_box_mode']=True
at.session_state['_route_box_mode_prev']=True
at.session_state['route_map_chart']={"selection":{"box":[{"x":[20.,21.],"y":[-37.,-36.]}]}}
at.run()
verify(at,'box single',3)
assert at.session_state['route_extra_waypoints']==[(20.5,-36.5)], at.session_state['route_extra_waypoints']
at.session_state['route_map_chart']={"selection":{"box":[{"x":[20.,21.],"y":[-37.,-36.]}]}}
at.run()
verify(at,'box duplicate',3)
assert at.session_state['route_extra_waypoints']==[(20.5,-36.5)]
at.session_state['route_map_chart']={"selection":{"box":[{"x":[21.,22.],"y":[-38.,-37.]}]}}
at.run()
verify(at,'box next',3)
assert at.session_state['route_extra_waypoints']==[(20.5,-36.5),(21.5,-37.5)]
at=start('optimize',5)
at.slider(key='cs9_opt_r_max').set_value(.30).run()
verify(at,'fallback',5)
assert any('没有可行候选' in m.value for m in at.warning)
at.button(key='cs9_opt_run').click().run()
verify(at,'rerun',5)
theme_toggle(at,'optimize',5)
at=start('home',1)
assert len(at.get('plotly_chart'))==1, '总览应仅保留 Hero 地图（三块态势板已删除）'
theme_toggle(at,'home',1)
at=start('map',3)
theme_toggle(at,'map',3)
at=start('compare',5)
theme_toggle(at,'compare',5)
at=start('extreme',3)
theme_toggle(at,'extreme',3)
at.button(key='extreme_open_news').click().run()
verify(at,'news')
assert at.session_state['_page_override']=='news'
theme_toggle(at,'news',0)
assert at.session_state['_page_override']=='news'
at.button(key='news_back_top').click().run()
verify(at,'back',3)
assert at.session_state[THEME_SESSION_KEY]=='abyss'
# 直接打开带 theme 的链接：应以 URL 为准，且按钮显示目标主题
at=start('map',3,theme='aegean')
assert at.session_state[THEME_SESSION_KEY]=='aegean'
assert at.button(key='theme_switch_btn').label.startswith('切换到 Abyss')
verify(at,'map / URL theme',3)
print('ALL PASSED',flush=True)
