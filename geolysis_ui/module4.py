"""Streamlit UI for engineering module 4."""
import streamlit as st
import logging
import hashlib
import pandas as pd
from io import StringIO
from geolysis_engine import combine_settlement_stage_movements, consolidation_time_rate, consolidation_time_rate_layers, consolidation_settlement_layers, consolidation_settlement_1d, secondary_compression_settlement, estimate_void_ratio_at_primary_end, immediate_elastic_settlement, excavation_rebound_recompression, excavation_rebound_recompression_layers, differential_settlement, usace_meyerhof_settlement_allowable, burland_burbidge_2025_settlement, burland_burbidge_2025_allowable_pressure, burland_burbidge_average_n60_from_profile, burland_burbidge_average_n60_from_ground_profile, consolidation_allowable_pressure, consolidation_allowable_pressure_layers, consolidation_influence_depth_review, consolidation_settlement_layers_from_stress_profile, boussinesq_rectangular_center_factor, usace_settlement_design_pressure, dmt_settlement_2025, dmt_modulus_settlement_2025, schmertmann_cpt_settlement_2025, menard_rousseau_pmt_settlement_2025, usace_footing_type




def _context_confirmation_key4(prefix, *context):
    """Bind a Module 4 applicability confirmation to the values reviewed."""
    token=hashlib.sha256(repr(tuple(context)).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{token}"


def _consolidation_degree_label4(degree_percent):
    """Format finite-time consolidation without rounding the asymptote to 100%."""
    value=float(degree_percent)
    if value>=99.95:
        return "趨近 100%（有限時間未達）"
    return f"{value:.1f}%"


_MODULE5_TRANSFER_REVIEW_KEYS4 = {
    # Bind the user's declaration that Module 4 and Module 5 share the same
    # ground profile / loading conditions to the actual method inputs.
    "m4_bb": (
        "m4_bb_profile", "m4_bb_use_m3_spt", "m3_profile_result",
        "m4_bb_q", "m4_bb_target", "m4_bb_sig0", "m4_bb_sigp",
        "m4_bb_hs", "m4_bb_years", "m4_bb_load", "m4_bb_n60",
        "m4_bb_oc", "m4_bb_gravel", "m4_bb_finesat", "m4_bb_decrease",
        "m4_bb_loose_layer_depth", "m4_bb_fs",
    ),
    "m4_dmt": (
        "m4_dmt_mode", "m4_dmt_layers", "m4_dmt_q", "m4_dmt_sig",
        "m4_dmt_target", "m4_dmt_fs",
    ),
    "m4_cpt": (
        "m4_cpt_layers", "m4_cpt_q", "m4_cpt_sigD", "m4_cpt_sigP",
        "m4_cpt_years", "m4_cpt_fs",
    ),
    "m4_pmt": (
        "m4_pmt_layers", "m4_pmt_soft_layers", "m4_pmt_q", "m4_pmt_sigD",
        "m4_pmt_pne", "m4_pmt_py", "m4_pmt_soil", "m4_pmt_state",
        "m4_pmt_rock_condition", "m4_pmt_ld", "m4_pmt_lc", "m4_pmt_round",
        "m4_pmt_fs",
    ),
    "m4_clay": (
        "m4c_layers", "m4c_z", "m4c_h", "m4c_sig0", "m4c_sigp",
        "m4c_e0", "m4c_cc", "m4c_cr", "m4c_target", "m4c_stress_method",
    ),
}


def _module5_transfer_review_context4(key_prefix):
    """Return method-specific Module 4 profile/load inputs reviewed against Module 5."""
    keys = _MODULE5_TRANSFER_REVIEW_KEYS4.get(key_prefix, ())
    context = []
    for key in keys:
        value = st.session_state.get(key)
        if isinstance(value, pd.DataFrame):
            # DataFrame repr truncates long profiles; hash all rows instead.
            value = hashlib.sha256(value.to_csv(index=True).encode("utf-8")).hexdigest()
        context.append((key, value))
    return tuple(context)


def _module5_transfer_value(*, key_prefix, label, field, width_m, length_m,
        footing_type=None, depth_m=None, water_depth_m=None, include_qeq=True,
        eccentricity_B_m=0.0, eccentricity_L_m=0.0):
    """Return a Module 5 capacity only after footing and groundwater geometry match.

    Missing Module 4 Df or Dw values, or legacy transfer data without Dw, are
    not treated as matches. Both caller values are comparison-only inputs.
    """
    transfer=st.session_state.get("m5_bearing_transfer")
    if not transfer:
        return None, None
    width_match=abs(float(width_m)-float(transfer["B_m"]))<=0.01
    length_match=abs(float(length_m)-float(transfer["L_m"]))<=0.01
    depth_match=(depth_m is not None and abs(float(depth_m)-float(transfer["Df_m"]))<=0.01)
    transfer_water_depth=transfer.get("Dw_m")
    water_depth_match=(water_depth_m is not None and transfer_water_depth is not None
        and abs(float(water_depth_m)-float(transfer_water_depth))<=0.01)
    # Footing type is mandatory; missing values must never disable compatibility checks.
    transfer_footing_type=transfer.get("footing_type")
    type_match=(footing_type is not None and transfer_footing_type is not None
        and str(footing_type)==str(transfer_footing_type))
    transfer_eB=float(transfer.get("eB_m",0.0))
    transfer_eL=float(transfer.get("eL_m",0.0))
    eccentricity_match=(abs(transfer_eB-float(eccentricity_B_m))<=0.01
        and abs(transfer_eL-float(eccentricity_L_m))<=0.01
        and abs(float(transfer.get("H_kN",0.0)))<=1e-6)
    if not (width_match and length_match and depth_match and water_depth_match and type_match and eccentricity_match):
        st.warning(
            f"Module 4 幾何與 Module 5 結果不一致，不能自動帶入 {label}。"
            f"Module 5：B={transfer['B_m']:.2f} m、L={transfer['L_m']:.2f} m、"
            f"Df={transfer['Df_m']:.2f} m、Dw={transfer.get('Dw_m', '未提供')} m、型式={transfer.get('footing_type', '未提供')}；"
            f"請統一基礎尺寸／埋深／地下水位／型式，或改用手動輸入。"
        )
        return None, None
    # USACE 2025 §5-2a requires effective footing dimensions for eccentric settlement.
    try:
        effective_b=float(transfer["B_effective_m"])
        effective_l=float(transfer["L_effective_m"])
    except (KeyError,TypeError,ValueError):
        st.warning("Module 5 跨模組資料缺少偏心荷載有效尺寸 B′、L′；請重新執行 Module 5 承載力計算後再帶入。")
        return None, None
    if effective_b<=0 or effective_l<=0:
        st.warning("Module 5 有效基礎尺寸 B′、L′ 不合理；已停止跨模組帶入。")
        return None, None
    transfer_id=str(transfer["transfer_id"])
    use_value=st.checkbox(
        f"使用 Module 5 靜力主承載力結果的 {label}（{float(transfer[field]):.1f} kPa）",
        value=False,key=f"{key_prefix}_use_m5_{transfer_id}")
    if not use_value:
        return None, None
    st.caption(
        f"來源：Module 5 {transfer['theory']}（靜力主承載力；水平基底／水平地表）；不含地震、斜坡地表或傾斜基底修正；qult={transfer['qult_gross_kpa']:.1f} kPa；"
        f"qa,net={transfer['qa_net_kpa']:.1f} kPa；qeq={transfer['qeq_gross_kpa']:.1f} kPa；"
        f"FS_bearing={transfer['FS_bearing']:.2f}。"
    )
    if not transfer.get("passes_bearing",False):
        st.warning("Module 5 實際承載力 FS 未達 3.0；此數值僅供沉陷壓力上限比較，不代表承載力設計合格。")
    review_context4=_module5_transfer_review_context4(key_prefix)
    review_token4=hashlib.sha256(repr((review_context4, width_m, length_m,
        depth_m, water_depth_m, eccentricity_B_m, eccentricity_L_m)).encode("utf-8")).hexdigest()[:12]
    context_key=(
        f"{key_prefix}_conditions_{transfer_id}_"
        f"{float(width_m):.2f}_{float(length_m):.2f}_"
        f"{float(depth_m or 0.0):.2f}_{float(water_depth_m or 0.0):.2f}_"
        f"{footing_type or 'any'}_{review_token4}"
    )
    same_conditions=st.checkbox(
        "已確認基礎埋深、地下水位、地層剖面及載重條件與 Module 5 相同，且本沉陷方法適用於水平基底／地表與中央垂直荷載",
        value=False,key=context_key,
        help="修改本模組的分層／試驗剖面、土層模式或主要載重輸入後，必須重新確認與 Module 5 的地層及載重條件仍相同。")
    if not same_conditions:
        st.warning("尚未確認沉陷分析與 Module 5 的埋深、地下水位、地層及載重條件一致；目前不套用跨模組承載力。")
        return None, None
    use_qeq=False
    if include_qeq:
        use_qeq=st.checkbox(
            f"同時採用 Module 5 的 gross 等效壓力 qeq（{float(transfer['qeq_gross_kpa']):.1f} kPa）",
            value=False,key=f"{key_prefix}_use_m5_qeq_{transfer_id}")
    return float(transfer[field]), (float(transfer["qeq_gross_kpa"]) if use_qeq else None)


def _settlement_eccentricity_inputs(key_prefix, width_m, length_m, footing_type):
    """Collect eccentricities and derive USACE 2025 effective settlement dimensions."""
    is_round=(footing_type=="round")
    eccentric=st.checkbox(
        "偏心荷載：以有效尺寸 B′、L′進行沉陷分析（壓力輸入請採 qeq）",
        value=False,key=f"{key_prefix}_eccentric_settlement",disabled=is_round)
    if is_round:
        st.caption("目前 PMT 圓形基礎介面不支援偏心橢圓有效面積；偏心圓形基礎須另行分析。")
        return float(width_m),float(length_m),0.0,0.0
    if not eccentric:
        return float(width_m),float(length_m),0.0,0.0
    col_b,col_l=st.columns(2)
    with col_b:
        max_eb=max(0.0,float(width_m)/6.0-0.001)
        e_b=st.number_input("短邊偏心距 eB [m]",0.0,max_eb,0.0,0.01,key=f"{key_prefix}_settlement_eb")
    if footing_type=="continuous":
        e_l=0.0
        st.caption("連續條形基礎只採短邊方向偏心；長邊方向偏心不適用。")
    else:
        with col_l:
            # Keep the effective dimensions ordered B' <= L' while respecting
            # the USACE middle-third limit in the long direction.
            max_el=max(0.0,min(float(length_m)/6.0-0.001,
                              (float(length_m)-float(width_m)+2.0*e_b)/2.0))
            e_l=st.number_input("長邊偏心距 eL [m]",0.0,max_el,0.0,0.01,key=f"{key_prefix}_settlement_el")
    b_eff=float(width_m)-2.0*e_b
    l_eff=float(length_m)-2.0*e_l
    pressure_formula=("qeq=V/B′−uD（連續基礎）" if footing_type=="continuous" else "qeq=V/(B′×L′)−uD（獨立／矩形基礎）")
    st.caption(f"依 USACE 2025 式 5-4～5-8：B′={b_eff:.3f} m、L′={l_eff:.3f} m；{pressure_formula}。V 須含基礎自重與覆土，uD 為基底揚壓；偏心距須在中三分點內。")
    return b_eff,l_eff,e_b,e_l


def _module5_settlement_dimensions(width_m, length_m, transfer_selected):
    """Use Module 5 effective B'/L' for a confirmed transfer; else physical B/L."""
    if not transfer_selected:
        return float(width_m), float(length_m)
    transfer=st.session_state.get("m5_bearing_transfer") or {}
    return float(transfer["B_effective_m"]), float(transfer["L_effective_m"])


def _pmt_transfer_footing_type(width_m, length_m, round_footing=False):
    """Map PMT geometry to Module 5's capacity-transfer footing categories.

    Module 5 publishes continuous for strip footings (L/B > 10) and isolated
    for rectangular footings. Round PMT footings stay distinct because Module 5
    does not provide a circular-footing capacity category.
    """
    if round_footing:
        return "round"
    return usace_footing_type(footing_width_m=width_m,footing_length_m=length_m)


def render_module_4(expanded=False):
    # ==============================================================================
    # 模組四：容許承載力與沉陷控制
    # ==============================================================================
    with st.expander("📏 模組四：容許承載力與沉陷控制", expanded):
        st.subheader("📏 模組四：容許承載力與沉陷控制")
        m5_transfer4=st.session_state.get("m5_bearing_transfer")
        if m5_transfer4:
            st.caption(f"已取得 Module 5 有效承載力結果：qult={m5_transfer4['qult_gross_kpa']:.1f} kPa、qa,net(FS=3.0)={m5_transfer4['qa_net_kpa']:.1f} kPa；基礎 B×L={m5_transfer4['B_m']:.2f}×{m5_transfer4['L_m']:.2f} m、Df={m5_transfer4['Df_m']:.2f} m、地下水位 Dw={m5_transfer4.get('Dw_m', '未提供')} m。各沉陷方法須核對相同 Df、Dw、基礎幾何及地層條件後，才可帶入。")
        else:
            st.caption("完成 Module 5 極限承載力計算、確認設計總垂直力並通過偏心接觸檢核後，可將有效 qult／qa,net 帶入本模組作沉陷壓力上限。")
        method4=st.selectbox("分析方法",["砂土／礫土：Burland–Burbidge SPT 法（USACE 2025）","DMT：增量拘束模數法（USACE 2025）","CPT：Schmertmann 沉陷法（USACE 2025）","PMT：Ménard–Rousseau 法（USACE 2025）","砂土：Meyerhof SPT 舊版經驗式（USACE 1992）","黏土：一維主固結沉陷控制法"],key='m4_method')
        if method4.startswith('砂土／礫土'):
            st.caption("依 USACE EM 1110-1-1905（2025）第 7-13 節，採 Burland & Burbidge SPT 法；使用基礎底至影響深度內的平均 N60，不是 (N1)60。可直接連結模組三剖面，並依基礎埋深將地表深度換算為基礎底下深度。")
            a,b,c=st.columns(3)
            with a:
                n4=st.number_input("影響深度內平均 N60",1.0,100.0,20.0,1.0,key='m4_bb_n60')
                width4=st.number_input("基礎短邊 B [m]",0.3,30.0,2.0,0.1,key='m4_bb_b')
                length4=st.number_input("基礎長邊 L [m]",min_value=float(width4),max_value=100.0,value=float(max(width4,3.0)),step=0.1,key='m4_bb_l')
            with b:
                q4=st.number_input("目前基礎底 gross q；偏心時輸入 qeq，並勾選偏心荷載選項 [kPa]",1.0,5000.0,150.0,5.0,key='m4_bb_q')
                target_bb4=st.number_input("容許總沉陷量 [mm]",1.0,200.0,25.0,1.0,key='m4_bb_target')
                fs_bb4=st.number_input("承載力安全係數 FS",1.1,10.0,3.0,0.1,key='m4_bb_fs')
                sig04=st.number_input("影響深度內平均初始有效應力 [kPa]",0.0,3000.0,100.0,5.0,key='m4_bb_sig0')
                sigp4=st.number_input("先期固結壓力 σ′p [kPa]（正常固結時採 σ′0）",1.0,5000.0,100.0,5.0,key='m4_bb_sigp')
            with c:
                hs4=st.number_input("基礎底下砂／礫層厚度 Hs [m]",0.1,100.0,10.0,0.5,key='m4_bb_hs')
                df_bb4=st.number_input("基礎埋深 Df [m]（連結模組三深度用）",0.0,30.0,1.5,0.1,key='m4_bb_df')
                dw_bb4=st.number_input("地下水位深度 Dw [m]（自地表；僅供 Module 5 條件比對）",0.0,100.0,5.0,0.1,key='m4_bb_dw')
                bb_type4=usace_footing_type(footing_width_m=width4,footing_length_m=length4)
                width4_calc,length4_calc,eB_bb4,eL_bb4=_settlement_eccentricity_inputs("m4_bb",width4,length4,bb_type4)
                transfer_qult4,transfer_qeq4=_module5_transfer_value(key_prefix="m4_bb",label="gross 極限承載力 qult",field="qult_gross_kpa",width_m=width4,length_m=length4,footing_type=bb_type4,depth_m=df_bb4,water_depth_m=dw_bb4,eccentricity_B_m=eB_bb4,eccentricity_L_m=eL_bb4)
                if transfer_qult4 is not None:
                    width4_calc,length4_calc=_module5_settlement_dimensions(width4,length4,True)
                if transfer_qult4 is not None and (abs(width4_calc-width4)>1e-6 or abs(length4_calc-length4)>1e-6):
                    st.info(f"偏心荷載沉陷分析採 Module 5 有效尺寸 B′×L′={width4_calc:.3f}×{length4_calc:.3f} m，而非原始尺寸 B×L={width4:.3f}×{length4:.3f} m（USACE 2025 §5-2a）。")
                qult4=(transfer_qult4 if transfer_qult4 is not None else st.number_input("模組五 gross 極限承載力 qult [kPa]（0＝不套用上限）",0.0,20000.0,0.0,10.0,key='m4_bb_qult'))
                q4_input=(transfer_qeq4 if transfer_qeq4 is not None else q4)
                if qult4>0 and fs_bb4<3.0: st.warning("FS 低於 USACE EM 1110-1-1905（2025）表 2-1 靜力承載力最低值 3.0；可供比較計算，但不可標示為符合該手冊靜力承載力安全要求。")
                years4=st.number_input(
                    "載重作用時間 [年]（Burland–Burbidge 時間修正限於 t≥3 年）",
                    min_value=3.0,max_value=100.0,value=30.0,step=0.5,key='m4_bb_years')
                st.caption(
                    "原始 Burland–Burbidge 方法的 C3 時間修正式適用於載重後至少 3 年；"
                    "未滿 3 年不外插此式，請改用具有短期適用依據的沉陷分析方法。"
                )
                loadtype4=st.selectbox("載重型態",["static","fluctuating"],format_func=lambda x:"靜態" if x=="static" else "反覆／波動",key='m4_bb_load')
            profile_text4=st.text_area("選填：逐深度 N60 CSV（深度自基礎底向下；必要欄位 Depth_below_base_m、N60；可加 Burland_Material）",value="",height=90,key='m4_bb_profile',placeholder="Depth_below_base_m,N60,Burland_Material\n0.5,18,fine_sand_silt_saturated\n1.0,20,standard\n1.5,22,gravel_sandy_gravel")
            m3_profile_data4=st.session_state.get('m3_profile_result')
            use_m3_spt_checkbox4=st.checkbox("直接使用模組三已校正 SPT 剖面（N60）",
                value=False,disabled=(m3_profile_data4 is None),key='m4_bb_use_m3_spt')
            # A disabled Streamlit checkbox can retain its previous session value.
            # Never let that stale True select a profile after Module 3 revokes it.
            use_m3_spt4=bool(use_m3_spt_checkbox4 and m3_profile_data4 is not None)
            if m3_profile_data4 is None:
                st.caption("尚無模組三有效 SPT 剖面；先在模組三輸入／上傳逐深度資料並完成修正後，此處即可直接帶入。")
                if use_m3_spt_checkbox4:
                    st.warning("模組三剖面已撤銷或尚未確認；舊的連結選擇不會被採用。")
            d,e=st.columns(2)
            with d:
                oc4=st.checkbox("超固結顆粒土（使用 σ′p 分段式）",key='m4_bb_oc')
                gravel4=st.checkbox("礫土／砂礫土（逐點 N60 × 1.25）",key='m4_bb_gravel')
            with e:
                fine_sat4=st.checkbox("地下水位以下飽和細砂／粉土（逐點 N60 > 15 套用膨脹修正）",key='m4_bb_finesat')
                ndecrease4=st.checkbox("N60 隨深度下降（Zi 改採 min(2B, 鬆弱層底深度)）",key='m4_bb_decrease')
            st.caption("若整個影響深度 Zi 均為同一材料，可使用全剖面修正勾選。混合地層可在模組三／手動 CSV 逐點填 Burland_Material：standard、fine_sand_silt_saturated 或 gravel_sandy_gravel；系統會依 USACE 第 7-13 節逐點修正 N60，再取算術平均。逐點分類與全剖面勾選不可同時使用。此處修正直接作用於 N60，不使用液化評估用的 (N1)60。")
            loose_layer4=None
            if ndecrease4:
                loose_layer4=st.number_input("鬆弱層底深度（自基礎底向下）[m]",min_value=0.1,max_value=100.0,value=float(hs4),step=0.1,key="m4_bb_loose_layer_depth")
                st.caption("此深度與砂／礫層總厚度 Hs 是不同參數；只有鬆弱層底恰好等於砂／礫層底時兩者才相同。預設值僅供起始輸入，請依 N60 剖面確認。影響深度 Zi=min(2B,鬆弱層底深度)，而 C2 仍使用總砂／礫層厚度 Hs。")
                st.caption("若使用單一平均 N60 輸入，請自行確認該平均值只取自基礎底至上述 Zi 的有效測點；若使用剖面 CSV 或模組三連結，系統會依 Zi 自動篩選。")
            try:
                n60_used4=n4
                if use_m3_spt4:
                    m3_has_burland_material4=('Burland_Material' in m3_profile_data4.columns and
                        m3_profile_data4['Burland_Material'].notna().any() and
                        m3_profile_data4['Burland_Material'].fillna('').astype(str).str.strip().ne('').any())
                    avg_bb=burland_burbidge_average_n60_from_ground_profile(
                        m3_profile_data4.to_dict('records'),foundation_depth_m=df_bb4,
                        width_m=width4_calc,granular_layer_thickness_m=hs4,n_decreases_with_depth=ndecrease4,
                        loose_layer_thickness_m=loose_layer4,
                        gravel_adjustment=(gravel4 if not m3_has_burland_material4 else False),
                        fine_sand_saturated=(fine_sat4 if not m3_has_burland_material4 else False))
                    n60_used4=avg_bb['N60_average']
                    st.caption(f"已由模組三地表深度扣除 Df={df_bb4:.2f} m，依 Zi={avg_bb['influence_depth_m']:.2f} m 篩選 {avg_bb['selected_count']} 筆有效 N60；{avg_bb['adjustments']}，平均 N60={n60_used4:.2f}。")
                    if m3_has_burland_material4 and (gravel4 or fine_sat4):
                        st.warning("本次使用模組三逐點 Burland_Material；全剖面礫土／細砂勾選不套用，避免重複修正。")
                    for _quality_warning in avg_bb.get('data_quality_warnings', []): st.warning(_quality_warning)
                    st.dataframe(pd.DataFrame([
                        {'基礎底下深度 z [m]':row[0],'原始 N60':row[1],
                         '逐點修正後 N60':row[2],'Burland 修正':adj}
                        for row,adj in zip(avg_bb['selected_profile'],avg_bb.get('selected_adjustments',[]))
                    ]),hide_index=True,use_container_width=True)
                elif profile_text4.strip():
                    prof_bb=pd.read_csv(StringIO(profile_text4))
                    manual_has_burland_material4=('Burland_Material' in prof_bb.columns and
                        prof_bb['Burland_Material'].notna().any() and
                        prof_bb['Burland_Material'].fillna('').astype(str).str.strip().ne('').any())
                    avg_bb=burland_burbidge_average_n60_from_profile(prof_bb.to_dict('records'),
                        width_m=width4_calc,granular_layer_thickness_m=hs4,n_decreases_with_depth=ndecrease4,
                        loose_layer_thickness_m=loose_layer4,
                        gravel_adjustment=(gravel4 if not manual_has_burland_material4 else False),
                        fine_sand_saturated=(fine_sat4 if not manual_has_burland_material4 else False))
                    n60_used4=avg_bb['N60_average']
                    st.caption(f"依 Zi={avg_bb['influence_depth_m']:.2f} m 篩選 {avg_bb['selected_count']} 筆測點；{avg_bb['adjustments']}，平均 N60={n60_used4:.2f}。")
                    if manual_has_burland_material4 and (gravel4 or fine_sat4):
                        st.warning("本次使用 CSV 逐點 Burland_Material；全剖面礫土／細砂勾選不套用，避免重複修正。")
                    for _quality_warning in avg_bb.get('data_quality_warnings', []): st.warning(_quality_warning)
                    st.dataframe(pd.DataFrame([
                        {'基礎底下深度 z [m]':row[0],'原始 N60':row[1],
                         '逐點修正後 N60':row[2],'Burland 修正':adj}
                        for row,adj in zip(avg_bb['selected_profile'],avg_bb.get('selected_adjustments',[]))
                    ]),hide_index=True,use_container_width=True)
                elif gravel4 or fine_sat4:
                    st.warning("目前以單一平均 N60 輸入；粒料修正將套用於平均值作近似。正式計算應先逐筆修正影響深度內的 N60，再計算算術平均；可使用模組三剖面或貼上 CSV。")
                zi_bb4=1.43*(width4_calc/0.3048)**0.7*0.3048
                if ndecrease4: zi_bb4=min(2.0*width4_calc,loose_layer4)
                if hs4 < zi_bb4-1e-9 and not ndecrease4:
                    st.warning("Hs 小於 Zi，依 USACE 式 7-33 套用有限厚度修正 C2。請確認下伏層的變形特性與有限厚度修正假設相符；若下伏層仍有顯著壓縮或較軟，C2 折減可能低估沉陷，應改用分層 CPT／DMT／固結沉陷分析。")
                bb_args=dict(n60_average=n60_used4,width_m=width4_calc,length_m=length4_calc,
                    initial_effective_stress_kpa=sig04,preconsolidation_stress_kpa=sigp4,
                    granular_layer_thickness_m=hs4,years=years4,load_type=loadtype4,
                    overconsolidated=oc4,gravel_adjustment=(gravel4 if not profile_text4.strip() and not use_m3_spt4 else False),
                    fine_sand_saturated=(fine_sat4 if not profile_text4.strip() and not use_m3_spt4 else False),
                    n_decreases_with_depth=ndecrease4,loose_layer_thickness_m=loose_layer4)
                pressure_check4=None
                if qult4>0:
                    pressure_check4=usace_settlement_design_pressure(
                        gross_equivalent_pressure_kpa=q4_input,
                        ultimate_bearing_kpa=qult4,
                        factor_of_safety=fs_bb4)
                    q4_used=pressure_check4['design_pressure_kpa']
                    capacity_limit4=pressure_check4['capacity_pressure_limit_kpa']
                    max_q4=min(5000.0,capacity_limit4)
                    if pressure_check4['capacity_limit_governs']:
                        st.warning(f"輸入 q／qeq={q4_input:.1f} kPa 高於 qult/FS={capacity_limit4:.1f} kPa；依 USACE 2025 沉陷壓力限制，計算改採 qult/FS。")
                    st.caption(f"承載力壓力上限：qult/FS = {qult4:.1f}/{fs_bb4:.2f} = {capacity_limit4:.1f} kPa。")
                else:
                    q4_used=q4
                    max_q4=5000.0
                    capacity_limit4=None
                    st.warning("尚未輸入模組五 gross qult；目前只做沉陷估算，尚未套用 USACE 2025 的 qult/FS 承載力壓力上限。")
                r=burland_burbidge_2025_settlement(gross_pressure_kpa=q4_used,**bb_args)
                qa_bb=burland_burbidge_2025_allowable_pressure(target_settlement_mm=target_bb4,max_pressure_kpa=max_q4,**bb_args)
                st.metric("沉陷＋承載力控制容許總接觸壓力",f"{qa_bb['qa_settlement_gross_kpa']:.1f} kPa")
                st.write(f"目前 q 採用值 = {q4_used:.1f} kPa 時，估算沉陷 = {r['settlement_mm']:.1f} mm ｜ 容許沉陷 = {target_bb4:.1f} mm")
                st.write(f"影響深度 Zi = {r['influence_depth_m']:.2f} m ｜ N60 採用值 = {r['N60_average_used']:.2f} ｜ Ic = {r['Ic_tsf_inv']:.5f} tsf⁻¹")
                st.write(f"形狀係數 C1 = {r['C1_shape']:.3f} ｜ 層厚係數 C2 = {r['C2_layer']:.3f} ｜ 時間係數 C3 = {r['C3_time']:.3f} ｜ {r['regime']}")
                st.caption(r['method'])
                st.warning(r['limitations'])
                if qa_bb['pressure_search_limit_reached'] and qult4>0 and capacity_limit4 is not None and capacity_limit4<=5000:
                    st.caption("容許壓力受模組五 qult/FS 上限控制；在該上限內，預估沉陷仍未超過目標值。")
                elif qa_bb['pressure_search_limit_reached']:
                    st.warning("5,000 kPa 搜尋上限內仍未達容許沉陷量，結果受搜尋上限控制，請檢查輸入。")
                if qa_bb['no_feasible_pressure']: st.error("即使不增加基礎接觸壓力，公式中的初始應力沉陷項仍已超過容許沉陷量；目前沒有可行的正接觸壓力解，請檢查 σ′0、N60、目標沉陷與方法適用性。")
                st.info("本方法使用 gross q／偏心時的 qeq，並以 gross qult/FS 作承載力上限；偏心基礎不可輸入 V/A 的平均壓力取代 qeq。若未輸入 qult，結果僅受沉陷控制。請確認模組五與本頁採用相同基礎尺寸、埋深、地下水及地層條件。")
            except Exception as exc:
                logging.exception("Unhandled application calculation error")
                st.error(f"Burland–Burbidge 沉陷估算失敗：{exc}")
        elif method4.startswith('DMT：'):
            st.caption("依 USACE EM 1110-1-1905（2025）式 3-41、4-13～4-15、7-10 及表 7-4。輸入經儀器校正後的 DMT corrected p0、p1、u0 與原位初始有效應力；系統逐層計算 ID、KD、ED、修正係數 RM、MDMT，再以 Boussinesq 中心線應力增量計算沉陷。")
            a,b,c=st.columns(3)
            with a:
                dmtB=st.number_input("基礎短邊 B [m]",0.3,30.0,2.0,0.1,key="m4_dmt_b")
                dmtL=st.number_input("基礎長邊 L [m]",min_value=float(dmtB),max_value=100.0,value=float(max(dmtB,2.0)),step=0.1,key="m4_dmt_l")
                dmtDf=st.number_input("基礎埋深 Df [m]（僅供 Module 5 幾何比對，不參與本法沉陷公式）",0.0,30.0,1.5,0.1,key="m4_dmt_df")
                dmtDw=st.number_input("地下水位深度 Dw [m]（自地表；僅供 Module 5 條件比對）",0.0,100.0,5.0,0.1,key="m4_dmt_dw")
                dmt_type=usace_footing_type(footing_width_m=dmtB,footing_length_m=dmtL)
                st.caption(f"依 USACE 2025 長寬比 L/B={dmtL/dmtB:.2f} 自動判定：{'連續條形基礎' if dmt_type=='continuous' else '獨立／矩形基礎'}（L/B > 10 才屬連續基礎）。")
            with b:
                dmtq=st.number_input("基礎底 gross q；偏心時輸入 qeq，並勾選偏心荷載選項 [kPa]",1.0,5000.0,150.0,5.0,key="m4_dmt_q")
                dmtsig=st.number_input("基礎底初始有效應力 σ′zD [kPa]",0.0,3000.0,100.0,5.0,key="m4_dmt_sig")
                dmtB_calc,dmtL_calc,dmt_eB,dmt_eL=_settlement_eccentricity_inputs("m4_dmt",dmtB,dmtL,dmt_type)
                dmt_transfer_qult,dmt_transfer_qeq=_module5_transfer_value(key_prefix="m4_dmt",label="gross 極限承載力 qult",field="qult_gross_kpa",width_m=dmtB,length_m=dmtL,footing_type=dmt_type,depth_m=dmtDf,water_depth_m=dmtDw,eccentricity_B_m=dmt_eB,eccentricity_L_m=dmt_eL)
                if dmt_transfer_qult is not None:
                    dmtB_calc,dmtL_calc=_module5_settlement_dimensions(dmtB,dmtL,True)
                if dmt_transfer_qult is not None and (abs(dmtB_calc-dmtB)>1e-6 or abs(dmtL_calc-dmtL)>1e-6):
                    st.info(f"DMT 沉陷採有效尺寸 B′×L′={dmtB_calc:.3f}×{dmtL_calc:.3f} m（USACE 2025 §5-2a）。")
                dmtqult=(dmt_transfer_qult if dmt_transfer_qult is not None else st.number_input("模組五 gross qult [kPa]（0＝不套用上限）",0.0,20000.0,0.0,10.0,key="m4_dmt_qult"))
                dmtq_input=(dmt_transfer_qeq if dmt_transfer_qeq is not None else dmtq)
            with c:
                dmtfs=st.number_input("承載力安全係數 FS",1.1,10.0,3.0,0.1,key="m4_dmt_fs")
                if dmtqult>0 and dmtfs<3.0: st.warning("FS 低於 USACE EM 1110-1-1905（2025）表 2-1 靜力承載力最低值 3.0；可供比較計算，但不可標示為符合該手冊靜力承載力安全要求。")
                dmtTarget=st.number_input("參考容許總沉陷 [mm]",1.0,200.0,25.0,1.0,key="m4_dmt_target")
            dmt_mode=st.selectbox("DMT 輸入資料型式",["corrected","MDMT"],format_func=lambda x:"corrected p0／p1／u0 讀值（由系統推算 MDMT）" if x=="corrected" else "直接輸入試驗解讀後 MDMT",key="m4_dmt_mode")
            dmt_text=st.text_area("DMT 分層 CSV（由基礎底開始，逐層向下）",
                value="",height=130,key="m4_dmt_layers",
                placeholder="corrected：Layer,thickness_m,p0_bar,p1_bar,u0_bar,sigma_v0_eff_bar；MDMT：Layer,depth_center_m,thickness_m,MDMT_kpa,I_sigma")
            st.caption("corrected 模式須輸入儀器校正後 p0/p1、u0、σ′v0（bar）；MDMT 模式直接輸入試驗解讀後拘束模數（kPa），可選填 I_sigma 以採用已核對的文獻／圖表值。")
            st.caption("MDMT 模式的 depth_center_m 是各層中心點距基礎底的深度，不是層底深度；若原始表列的是層底深度 z_bottom，請換算 depth_center=z_bottom−thickness/2。層厚區間須連續且不得重疊，並應涵蓋計算影響深度。")
            try:
                if not dmt_text.strip():
                    st.info("請貼上 DMT 分層資料後計算；系統不會用示範模數代替現場試驗。")
                else:
                    dmt_layers=pd.read_csv(StringIO(dmt_text)).to_dict("records")
                    if dmt_mode=="MDMT":
                        result_dmt=dmt_modulus_settlement_2025(
                            layers=dmt_layers,footing_width_m=dmtB_calc,footing_length_m=dmtL_calc,
                            gross_pressure_kpa=dmtq_input,base_effective_stress_kpa=dmtsig,
                            ultimate_bearing_kpa=(dmtqult if dmtqult>0 else None),
                            factor_of_safety=dmtfs,footing_type=dmt_type)
                    else:
                        result_dmt=dmt_settlement_2025(
                            layers=dmt_layers,footing_width_m=dmtB_calc,footing_length_m=dmtL_calc,
                            gross_pressure_kpa=dmtq_input,base_effective_stress_kpa=dmtsig,
                            ultimate_bearing_kpa=(dmtqult if dmtqult>0 else None),
                            factor_of_safety=dmtfs,footing_type=dmt_type)
                    st.metric("DMT 估算總沉陷",f"{result_dmt['settlement_mm']:.2f} mm")
                    for dmt_warning in result_dmt.get("warnings", []):
                        st.warning(dmt_warning)
                    st.write(f"採用 gross 壓力 = {result_dmt['gross_pressure_used_kpa']:.1f} kPa ｜ 新增壓力 = {result_dmt['net_pressure_increment_kpa']:.1f} kPa ｜ 參考容許沉陷 = {dmtTarget:.1f} mm")
                    if result_dmt["capacity_limit_governs"]:
                        st.warning(f"輸入 gross q／qeq={dmtq_input:.1f} kPa 高於 qult/FS={result_dmt['capacity_pressure_limit_kpa']:.1f} kPa；依 USACE 2025 壓力限制，沉陷計算已改採 qult/FS。")
                    if result_dmt.get("profile_ends_at_minimum_depth"):
                        st.warning(
                            f"本次 DMT 剖面僅達最低影響深度 {result_dmt['influence_depth_required_m']:.2f} m。"
                            "USACE Table 7-4 規定若底部應力增量仍不可忽略，須繼續納入更深土層；"
                            "請確認底部 Δσz 已可忽略，否則補入更深 DMT 分層後重算。系統不自行判定此工程門檻。"
                        )
                    st.dataframe(pd.DataFrame(result_dmt["layer_results"]),hide_index=True,use_container_width=True)
                    if result_dmt["settlement_mm"]>dmtTarget:
                        st.warning("估算沉陷超過目前設定的參考容許值；實際容許值仍須依結構型式、使用需求及差異沉陷共同決定。")
                    else:
                        st.caption("估算沉陷未超過目前設定的參考值；不代表整體服務性或承載力檢核已通過。")
                    if dmtqult<=0:
                        st.warning("未輸入模組五 qult；此結果未套用 USACE 2025 的 qult/FS 壓力上限。")
                    st.caption(result_dmt["method"])
                    st.warning(result_dmt["limitations"])
            except Exception as exc:
                logging.exception("DMT settlement calculation failed")
                st.error(f"DMT 沉陷估算失敗：{exc}")
        elif method4.startswith('CPT：'):
            st.caption("依 USACE EM 1110-1-1905（2025）式 7-16～7-26。以 CPT 實測 qc 計算等效 Es，依基礎長寬比建立 Iz 深度分布，逐層加總沉陷。原始經驗模數主要適用於年輕（<100 年）、正常固結、潔淨矽砂；不應直接套用於黏土、有機土或膠結土。")
            a,b,c=st.columns(3)
            with a:
                cptB=st.number_input("基礎短邊 B [m]",0.3,30.0,2.0,0.1,key="m4_cpt_b")
                cptL=st.number_input("基礎長邊 L [m]",min_value=float(cptB),max_value=100.0,value=float(max(cptB,2.0)),step=0.1,key="m4_cpt_l")
                cptDf=st.number_input("基礎埋深 Df [m]（僅供 Module 5 幾何比對，不參與本法沉陷公式）",0.0,30.0,1.5,0.1,key="m4_cpt_df")
                cptDw=st.number_input("地下水位深度 Dw [m]（自地表；僅供 Module 5 條件比對）",0.0,100.0,5.0,0.1,key="m4_cpt_dw")
                cptType=usace_footing_type(footing_width_m=cptB,footing_length_m=cptL)
                st.caption(f"依 USACE 2025 長寬比 L/B={cptL/cptB:.2f} 自動判定：{'連續條形基礎' if cptType=='continuous' else '獨立／矩形基礎'}（L/B > 10 才屬連續基礎）。")
            with b:
                cptq=st.number_input("基礎底 gross q；偏心時輸入 qeq，並勾選偏心荷載選項 [kPa]",1.0,5000.0,150.0,5.0,key="m4_cpt_q")
                cptSigD=st.number_input("基礎底初始有效應力 σ′zD [kPa]",0.0,3000.0,100.0,5.0,key="m4_cpt_sigD")
                cptSigP=st.number_input("Iz 峰值深度初始有效應力 σ′zp [kPa]",1.0,5000.0,150.0,5.0,key="m4_cpt_sigP")
            with c:
                cptB_calc,cptL_calc,cpt_eB,cpt_eL=_settlement_eccentricity_inputs("m4_cpt",cptB,cptL,cptType)
                cpt_transfer_qult,cpt_transfer_qeq=_module5_transfer_value(key_prefix="m4_cpt",label="gross 極限承載力 qult",field="qult_gross_kpa",width_m=cptB,length_m=cptL,footing_type=cptType,depth_m=cptDf,water_depth_m=cptDw,eccentricity_B_m=cpt_eB,eccentricity_L_m=cpt_eL)
                if cpt_transfer_qult is not None:
                    cptB_calc,cptL_calc=_module5_settlement_dimensions(cptB,cptL,True)
                if cpt_transfer_qult is not None and (abs(cptB_calc-cptB)>1e-6 or abs(cptL_calc-cptL)>1e-6):
                    st.info(f"CPT 沉陷採有效尺寸 B′×L′={cptB_calc:.3f}×{cptL_calc:.3f} m（USACE 2025 §5-2a）。")
                cptQult=(cpt_transfer_qult if cpt_transfer_qult is not None else st.number_input("模組五 gross qult [kPa]（0＝不套用上限）",0.0,20000.0,0.0,10.0,key="m4_cpt_qult"))
                cptq_input=(cpt_transfer_qeq if cpt_transfer_qeq is not None else cptq)
                cptFs=st.number_input("承載力安全係數 FS",1.1,10.0,3.0,0.1,key="m4_cpt_fs")
                if cptQult>0 and cptFs<3.0: st.warning("FS 低於 USACE EM 1110-1-1905（2025）表 2-1 靜力承載力最低值 3.0；可供比較計算，但不可標示為符合該手冊靜力承載力安全要求。")
                cptYears=st.number_input("載重作用時間 [年]",0.01,100.0,50.0,0.5,key="m4_cpt_years")
            cptText=st.text_area("CPT 分層 CSV（由基礎底開始，逐層向下；qc 為實測錐尖阻抗）",
                value="",height=120,key="m4_cpt_layers",
                placeholder="Layer,thickness_m,qc_kpa\n1,0.25,8000\n2,0.25,9500\n…（需涵蓋完整影響深度）")
            st.caption("σ′zp 應取自有效應力剖面在峰值 Iz 深度的位置；矩形基礎峰值深度依 L/B 由 B/2 至 B 內插，連續基礎取 B。CPT qc 不可將 qc−σv0 的淨值誤填為 qc。")
            cpt_soil_context4=(cptText,float(cptB_calc),float(cptL_calc),cptType,float(cptYears),float(cptDf),float(cptDw))
            cptSoilConfirmed=st.checkbox("已確認影響範圍為年輕（<100 年）、正常固結、潔淨矽砂；非黏土、有機土或膠結土",value=False,key=_context_confirmation_key4("m4_cpt_soil_confirm",*cpt_soil_context4))
            if not cptSoilConfirmed:
                st.warning("Schmertmann CPT 經驗式的 qc–Es 關係有明確土類與地質年齡適用限制；未確認前不執行計算。若為其他土類，請改用適用的 DMT／PMT／固結分析或另有依據的方法。")
            try:
                if not cptText.strip():
                    st.info("請貼上 CPT qc 分層資料後計算；不以通用 Es 預設值代替現地試驗。")
                else:
                    cptLayers=pd.read_csv(StringIO(cptText)).to_dict("records")
                    cptResult=schmertmann_cpt_settlement_2025(
                        layers=cptLayers,footing_width_m=cptB_calc,footing_length_m=cptL_calc,
                        gross_pressure_kpa=cptq_input,base_effective_stress_kpa=cptSigD,
                        peak_effective_stress_kpa=cptSigP,years=cptYears,
                        ultimate_bearing_kpa=(cptQult if cptQult>0 else None),
                        factor_of_safety=cptFs,footing_type=cptType,
                        soil_applicability_confirmed=cptSoilConfirmed)
                    st.metric("CPT 估算總沉陷",f"{cptResult['settlement_mm']:.2f} mm")
                    st.write(f"採用 gross 壓力 = {cptResult['gross_pressure_used_kpa']:.1f} kPa ｜ 新增壓力 = {cptResult['net_pressure_increment_kpa']:.1f} kPa ｜ Izp = {cptResult['Iz_peak']:.3f} ｜ C1 = {cptResult['C1_embedment']:.3f} ｜ C2 = {cptResult['C2_creep']:.3f}")
                    if cptResult["capacity_limit_governs"]:
                        st.warning(f"輸入 gross q／qeq={cptq_input:.1f} kPa 高於 qult/FS={cptResult['capacity_pressure_limit_kpa']:.1f} kPa；依 USACE 2025 壓力限制，沉陷計算已改採 qult/FS。")
                    st.dataframe(pd.DataFrame(cptResult["layer_results"]),hide_index=True,use_container_width=True)
                    if cptQult<=0:
                        st.warning("未輸入模組五 qult；此結果未套用 USACE 2025 的 qult/FS 壓力上限。")
                    st.caption(cptResult["method"])
                    st.warning(cptResult["limitations"])
            except Exception as exc:
                logging.exception("Schmertmann CPT settlement calculation failed")
                st.error(f"CPT 沉陷估算失敗：{exc}")
        elif method4.startswith('PMT：'):
            st.caption("依 USACE EM 1110-1-1905（2025）式 7-11／7-12、表 7-5／7-6 及圖 7-11／7-12。可計算深層均質沉陷；軟弱／鬆散層至少檢核 2B（L/B>10 條形基礎 6B），若更深處 Δσz 仍達 0.1q，須延伸納入至應力增量可忽略處。")
            a,b,c=st.columns(3)
            with a:
                pmtB=st.number_input("基礎寬度／圓形基礎等效直徑 B [m]",0.3,30.0,2.0,0.1,key="m4_pmt_b")
                pmtRound=st.checkbox("圓形基礎（λd = λc = 1；L 取等效直徑）",value=False,key="m4_pmt_round")
                pmtL=pmtB if pmtRound else st.number_input("基礎長度 L [m]",min_value=float(pmtB),max_value=100.0,value=float(max(pmtB,2.0)),step=0.1,key="m4_pmt_l")
                pmtDf=st.number_input("基礎埋深 Df [m]（僅供 Module 5 幾何比對，不參與本法沉陷公式）",0.0,30.0,1.5,0.1,key="m4_pmt_df")
                pmtDw=st.number_input("地下水位深度 Dw [m]（自地表；僅供 Module 5 條件比對）",0.0,100.0,5.0,0.1,key="m4_pmt_dw")
            with b:
                pmt_pressure_label=("圓形基礎 gross q [kPa]（目前不支援偏心橢圓有效面積，偏心時請勿直接輸入 qeq）"
                    if pmtRound else "基礎底 gross q；偏心時輸入 qeq，並勾選偏心荷載選項 [kPa]")
                pmtq=st.number_input(pmt_pressure_label,1.0,5000.0,150.0,5.0,key="m4_pmt_q")
                pmtSigD=st.number_input("基礎底初始有效應力 σ′zD [kPa]",0.0,3000.0,100.0,5.0,key="m4_pmt_sigD")
                pmtPne=st.number_input("PMT 等效淨極限壓力 pne [kPa]",0.0,20000.0,0.0,10.0,key="m4_pmt_pne")
            with c:
                pmt_type_transfer=_pmt_transfer_footing_type(pmtB,pmtL,pmtRound)
                pmtB_calc,pmtL_calc,pmt_eB,pmt_eL=_settlement_eccentricity_inputs("m4_pmt",pmtB,pmtL,pmt_type_transfer)
                pmt_transfer_qult,pmt_transfer_qeq=_module5_transfer_value(key_prefix="m4_pmt",label="gross 極限承載力 qult",field="qult_gross_kpa",width_m=pmtB,length_m=pmtL,footing_type=pmt_type_transfer,depth_m=pmtDf,water_depth_m=pmtDw,eccentricity_B_m=pmt_eB,eccentricity_L_m=pmt_eL)
                if pmt_transfer_qult is not None:
                    pmtB_calc,pmtL_calc=_module5_settlement_dimensions(pmtB,pmtL,True)
                if abs(pmtB_calc-pmtB)>1e-6 or abs(pmtL_calc-pmtL)>1e-6:
                    st.info(f"PMT 沉陷採有效尺寸 B′×L′={pmtB_calc:.3f}×{pmtL_calc:.3f} m；有效長寬比 L′/B′={pmtL_calc/pmtB_calc:.2f}，λd、λc 應依此比值核對（USACE 2025 §5-2a）。")
                pmtQu=(pmt_transfer_qult if pmt_transfer_qult is not None else st.number_input("模組五 gross qult [kPa]（0＝不套用上限）",0.0,20000.0,0.0,10.0,key="m4_pmt_qult"))
                pmtq_input=(pmt_transfer_qeq if pmt_transfer_qeq is not None else pmtq)
                pmtFs=st.number_input("承載力安全係數 FS",1.1,10.0,3.0,0.1,key="m4_pmt_fs")
                if pmtQu>0 and pmtFs<3.0: st.warning("FS 低於 USACE EM 1110-1-1905（2025）表 2-1 靜力承載力最低值 3.0；可供比較計算，但不可標示為符合該手冊靜力承載力安全要求。")
                pmtPy=st.number_input("PMT 屈服壓力 Py [kPa]",0.0,20000.0,0.0,10.0,key="m4_pmt_py")
                pmtSoil=st.selectbox("土類（表 7-6）",["sand","sand_gravel","silt","clay","peat","rock"],format_func=lambda x:{"sand":"砂土","sand_gravel":"砂礫土","silt":"粉土","clay":"黏土","peat":"泥炭","rock":"岩石"}[x],key="m4_pmt_soil")
            pmtRockCondition=None
            if pmtSoil=="rock":
                pmtState="auto"
                pmtRockCondition=st.selectbox("岩體分類（表 7-6）",[
                    "extremely_fractured","other","slightly_fractured_or_extremely_weathered"
                ],format_func=lambda x:{"extremely_fractured":"極度破碎（α=1/3）","other":"其他岩體（α=1/2）","slightly_fractured_or_extremely_weathered":"輕度破碎或極度風化（α=2/3）"}[x],key="m4_pmt_rock_condition")
                st.caption("岩石 α 依 USACE Table 7-6 岩體狀態直接選取，不使用土壤 E/pne 固結狀態判讀。")
            else:
                pmtState=st.selectbox("土層狀態（表 7-6）",["auto","normally_consolidated","overconsolidated","weathered_remolded"],format_func=lambda x:{"auto":"依 Ed／Ec 各自 E/pne 比值自動選 α","normally_consolidated":"正常固結","overconsolidated":"過固結","weathered_remolded":"風化／重塑"}[x],key="m4_pmt_state")
                st.caption("自動判讀僅依表 7-6 的 E/pne 區間選取過固結或正常固結 α；若判定為風化／重塑土，須有地質與試驗依據並明確選擇該狀態，不可只憑 E/pne 推定。")
            if pmtSoil=="peat" and pmtState=="auto":
                st.warning("USACE Table 7-6 僅列正常固結泥炭 α=1；須先確認泥炭為正常固結，並明確選擇「正常固結」，不可由 E/pne 自動推定。")
            if pmtRound:
                pmtLd=pmtLc=1.0
                st.caption("圓形基礎依 USACE Figure 7-11，λd = λc = 1。")
            else:
                x,y=st.columns(2)
                with x:
                    pmtLd=st.number_input("λd（依 Figure 7-11 讀值）",1.0,2.5,2.35,0.01,key="m4_pmt_ld")
                with y:
                    pmtLc=st.number_input("λc（依 Figure 7-11 讀值）",1.0,1.5,1.44,0.01,key="m4_pmt_lc")
                st.caption("Figure 7-11 圖示約 λd=1.1–2.35、λc=1.08–1.44（L/B 約 1–10）；輸入範圍限制在圖表座標內，且 λd 不可小於 λc。預設採圖表高端值作保守起始值，請依實際 L/B 讀圖後調整；若 L/B>10，不可外插，請採圖表 L/B=10 端點並註明。")
                pmt_lambda_context4=(float(pmtB_calc),float(pmtL_calc),bool(pmtRound),float(pmtLd),float(pmtLc))
                pmtLambdaConfirmed=st.checkbox("已依本次採用的 L/B（偏心時為 L′/B′）從 USACE Figure 7-11 核對 λd、λc",value=False,key=_context_confirmation_key4("m4_pmt_lambda_confirm",*pmt_lambda_context4))
            pmtSoftText=st.text_area("選填：PMT 軟弱／鬆散夾層 CSV（E_L 為該層 E0 調和平均，單位 kPa）",
                value="",height=90,key="m4_pmt_soft_layers",
                placeholder="depth_center_m,thickness_m,E_L_kpa,pne_kpa,I_sigma\n1.0,0.5,5000,600,0.129")
            st.caption("PMT 軟弱層的 depth_center_m 是層中心點距基礎底的深度；若資料表給層底深度，請用 z_bottom−thickness/2 換算。各層厚度區間不可重疊，系統會檢查重疊。")
            pmtText=st.text_area("PMT 分組模數 CSV（E0 單位 kPa；依 Figure 7-12 分組）",
                value="",height=130,key="m4_pmt_layers",
                placeholder="group,E0_kpa\nE1,12000\nE2,15000\nE345,18000\nE678,22000\nE916,25000\n…（每組可有多筆試驗值）")
            st.caption("五組代表深度：E1=0–0.5B；E2=0.5–1B；E345=1–2.5B；E678=2.5–4B；E916=4–8B。每組以調和平均計算。pne 請採模組五／PMT 剪力區的等效淨極限壓力；設計壓力不可超過 PMT 屈服壓力 Py。")
            pmt_deep_context4=(float(pmtB_calc),float(pmtL_calc),pmt_type_transfer,float(pmtDf),float(pmtDw),pmtSoftText,pmtText,pmtSoil,pmtState,float(pmtq_input),float(pmtSigD),float(pmtPne),float(pmtPy))
            pmtDeepConfirmed=st.checkbox("若沒有軟弱層資料：已確認為深層且相對均質土層",value=False,key=_context_confirmation_key4("m4_pmt_deep_confirm",*pmt_deep_context4))
            pmt_soft_context4=(pmtSoftText,float(pmtB_calc),float(pmtL_calc),pmt_type_transfer,float(pmtDf),float(pmtDw),float(pmtq_input),float(pmtSigD),float(pmtQu),float(pmtFs),float(pmtPy))
            pmtSoftConfirmed=st.checkbox("已辨識並列出基礎下方至少 2B（條形基礎 6B），並延伸至 Δσz < 0.1q 的所有軟弱／鬆散層",value=False,key=_context_confirmation_key4("m4_pmt_soft_confirm",*pmt_soft_context4))
            try:
                if not pmtText.strip():
                    st.info("請貼上五組 PMT E0 試驗值後計算。")
                else:
                    pmtRows=pd.read_csv(StringIO(pmtText)).to_dict("records")
                    if not pmtRound and not pmtLambdaConfirmed:
                        st.error("非圓形基礎須先依文獻圖 7-11 確認 λd、λc。")
                    else:
                        pmtResult=menard_rousseau_pmt_settlement_2025(
                            pmt_moduli=pmtRows,footing_width_m=pmtB_calc,footing_length_m=pmtL_calc,
                            gross_pressure_kpa=pmtq_input,base_effective_stress_kpa=pmtSigD,
                            equivalent_net_limit_pressure_kpa=pmtPne,
                            yield_pressure_kpa=pmtPy,
                            soil_type=pmtSoil,consolidation_state=pmtState,
                            rock_condition=pmtRockCondition,
                            lambda_d=pmtLd,lambda_c=pmtLc,round_footing=pmtRound,
                            ultimate_bearing_kpa=(pmtQu if pmtQu>0 else None),
                            factor_of_safety=pmtFs,
                            deep_uniform_deposit_confirmed=pmtDeepConfirmed,
                            soft_layers=(pd.read_csv(StringIO(pmtSoftText)).to_dict("records") if pmtSoftText.strip() else None),
                            soft_layer_profile_reviewed=pmtSoftConfirmed)
                        st.metric("PMT 估算總沉陷",f"{pmtResult['settlement_mm']:.2f} mm")
                        st.write(f"剪切變形沉陷 = {pmtResult['deviatoric_settlement_mm']:.2f} mm ｜ 體積變形沉陷 = {pmtResult['spherical_settlement_mm']:.2f} mm ｜ 軟弱層修正 = {pmtResult['soft_layer_settlement_mm']:.2f} mm")
                        if pmtResult["soft_layer_results"]:
                            st.dataframe(pd.DataFrame(pmtResult["soft_layer_results"]),hide_index=True,use_container_width=True)
                        st.write(f"採用 gross 壓力 = {pmtResult['gross_pressure_used_kpa']:.1f} kPa ｜ Ed = {pmtResult['Ed_kpa']:.0f} kPa ｜ Ec = {pmtResult['Ec_kpa']:.0f} kPa ｜ αd = {pmtResult['alpha_d']:.3f} ｜ αc = {pmtResult['alpha_c']:.3f}")
                        if pmtResult["capacity_limit_governs"]:
                            st.warning(f"輸入 gross q／qeq={pmtq_input:.1f} kPa 高於 qult/FS={pmtResult['capacity_pressure_limit_kpa']:.1f} kPa；依 USACE 2025 壓力限制，沉陷計算已改採 qult/FS。")
                        st.dataframe(pd.DataFrame([{"分組":k,"調和平均 E0 [kPa]":v} for k,v in pmtResult["group_harmonic_means_kpa"].items()]),hide_index=True,use_container_width=True)
                        if pmtQu<=0:
                            st.warning("未輸入模組五 qult；此結果未套用 USACE 2025 的 qult/FS 壓力上限。")
                        st.caption(pmtResult["method"])
                        st.warning(pmtResult["limitations"])
            except Exception as exc:
                logging.exception("Menard-Rousseau PMT settlement calculation failed")
                st.error(f"PMT 沉陷估算失敗：{exc}")
        elif method4.startswith('砂土：'):
            st.caption("舊版 USACE EM 1110-1-1905（1992）Meyerhof SPT 經驗式；已由 2025 版手冊取代，僅保留作歷史方法比較，不作預設設計方法。此簡化式僅輸入單一 B，未處理偏心有效面積、qeq 或長寬比效應；僅限同心垂直荷載初步比較，偏心工況請改用現行方法。")
            a,b,c=st.columns(3)
            with a:
                n4=st.number_input("基礎影響範圍代表 N60",min_value=1.0,max_value=100.0,value=float(max(1,round(st.session_state.get('m3_current_n60',18.0),1))),step=1.0,key='m4_n60')
                width4=st.number_input("基礎寬度 B [m]",0.3,30.0,2.5,0.1,key='m4_b')
            with b:
                depth4=st.number_input("基礎埋深 Df [m]",0.0,30.0,1.5,0.1,key='m4_df')
                settle4=st.number_input("容許總沉陷量 [mm]",5.0,100.0,25.0,5.0,key='m4_settle')
            with c:
                energy4=st.selectbox("N 值能量基準",[55,70],index=1,key='m4_energy')
                mat4=st.checkbox("筏基／Mat foundation",key='m4_mat')
            try:
                r=usace_meyerhof_settlement_allowable(n60=n4,width_m=width4,embedment_m=depth4,settlement_mm=settle4,energy_percent=energy4,mat=mat4)
                st.metric("沉陷控制容許承載壓力（初估）",f"{r['qa_settlement_kPa']:.1f} kPa")
                st.write(f"1 inch 沉陷基準：{r['qa_1in_kPa']:.1f} kPa ｜ 埋深係數 Kd = {r['Kd']:.3f} ｜ 寬度 = {r['width_ft']:.2f} ft")
                st.caption(r['method'])
                st.warning(r['limitations'])
            except Exception as exc:
                logging.exception("Unhandled application calculation error")
                st.error(f"砂土容許承載力估算失敗：{exc}")
            st.info("此法是砂土 SPT 經驗法，不適用於黏土固結沉陷；採用時須確認 N 值代表基礎影響深度範圍，且不可重複作地下水修正。")
        else:
            st.caption("以 e–log σ′ 一維主固結理論計算；可選用 Boussinesq 矩形均布荷載中心點應力解，或 2:1 簡化法。亦可輸入多層 CSV，逐層計算後加總主固結沉陷。")
            stress_method_clay4=st.selectbox("垂直應力增量分布",["Boussinesq","2:1"],format_func=lambda x:"Boussinesq 矩形均布荷載（較建議）" if x=="Boussinesq" else "2:1 簡化法（初步估算）",key='m4c_stress_method')
            a,b,c=st.columns(3)
            with a:
                qB=st.number_input("基礎寬度 B [m]",0.3,50.0,2.0,0.1,key='m4c_b')
                qL=st.number_input("基礎長度 L [m]",min_value=float(qB),max_value=100.0,value=float(max(qB,3.0)),step=0.1,key='m4c_l')
                clayDf=st.number_input("基礎埋深 Df [m]（僅供 Module 5 幾何比對，不參與本法沉陷公式）",0.0,30.0,1.5,0.1,key='m4c_df')
                clayDw=st.number_input("地下水位深度 Dw [m]（自地表；僅供 Module 5 條件比對）",0.0,100.0,5.0,0.1,key='m4c_dw')
                zc=st.number_input("單一壓縮層中點距基礎底 z [m]",0.0,100.0,3.0,0.1,key='m4c_z')
            with b:
                Hc=st.number_input("單一壓縮層厚度 H [m]",0.1,100.0,5.0,0.1,key='m4c_h')
                sig0=st.number_input("初始有效垂直應力 σ′0 [kPa]",1.0,3000.0,100.0,5.0,key='m4c_sig0')
                sigp=st.number_input("先期固結壓力 σ′p [kPa]",1.0,5000.0,150.0,5.0,key='m4c_sigp')
            with c:
                e0=st.number_input("初始孔隙比 e0",0.1,3.0,0.8,0.05,key='m4c_e0')
                Cc=st.number_input("壓縮指數 Cc",0.001,2.0,0.30,0.01,key='m4c_cc')
                Cr=st.number_input("再壓縮指數 Cr",0.0,1.0,0.05,0.01,key='m4c_cr')
                target4=st.number_input("容許主固結沉陷 [mm]",1.0,200.0,25.0,1.0,key='m4c_target')
                clay_type4=usace_footing_type(footing_width_m=qB,footing_length_m=qL)
                qB_calc,qL_calc,clay_eB,clay_eL=_settlement_eccentricity_inputs("m4_clay",qB,qL,clay_type4)
                clay_transfer_qa,_=_module5_transfer_value(key_prefix="m4_clay",label="淨容許承載力 qa,net（FS=3.0）",field="qa_net_kpa",width_m=qB,length_m=qL,footing_type=clay_type4,depth_m=clayDf,water_depth_m=clayDw,include_qeq=False,eccentricity_B_m=clay_eB,eccentricity_L_m=clay_eL)
                if clay_transfer_qa is not None:
                    qB_calc,qL_calc=_module5_settlement_dimensions(qB,qL,True)
                if clay_transfer_qa is not None and (abs(qB_calc-qB)>1e-6 or abs(qL_calc-qL)>1e-6):
                    st.info(f"一維固結沉陷採 Module 5 有效尺寸 B′×L′={qB_calc:.3f}×{qL_calc:.3f} m（USACE 2025 §5-2a）。")
                qcap_clay4=(clay_transfer_qa if clay_transfer_qa is not None else st.number_input("模組五 qa,net 承載力上限 [kPa]（0＝不套用）",0.0,20000.0,0.0,10.0,key='m4c_qcap'))
            st.caption("多層固結 CSV 的 Depth_center_m 是各層中心距「基礎底面」向下的深度，供 Boussinesq／2:1 基礎荷載應力影響係數使用；不可直接填自地表的絕對深度，若資料自地表量測，須先扣除基礎埋深。")
            layers_text4=st.text_area("選填：多層固結 CSV（填入後取代上方單一壓縮層參數；可選填 Stress_factor）",value="",height=110,key='m4c_layers',placeholder="Layer,Depth_center_m,Thickness_m,e0,Cc,Cr,Sigma0_kPa,SigmaP_kPa,Stress_factor\n1,1.5,3.0,0.8,0.30,0.05,60,100,0.85\n2,5.0,4.0,0.9,0.40,0.06,100,150,0.42")
            try:
                max_clay_q=min(5000.0,qcap_clay4) if qcap_clay4>0 else 5000.0
                stress_ratio_clay4=None
                if layers_text4.strip():
                    layer_rows=pd.read_csv(StringIO(layers_text4)).to_dict('records')
                    r=consolidation_allowable_pressure_layers(layers=layer_rows,footing_width_m=qB_calc,
                        footing_length_m=qL_calc,target_settlement_mm=target4,stress_method=stress_method_clay4,
                        max_pressure_kpa=max_clay_q)
                    qa_clay_settlement=r['qa_primary_consolidation_kpa']
                    st.dataframe(pd.DataFrame(r['layer_results']),hide_index=True,use_container_width=True)
                    for _depth_warning in r.get("warnings", []): st.warning(_depth_warning)
                    st.caption(f"固結剖面底深 {r['profile_bottom_m']:.2f} m；USACE 最低影響深度 {r['minimum_influence_depth_m']:.2f} m；底界估算 Iσ={r['bottom_stress_factor']:.3f}。此為深度完整性篩檢，仍須依下伏層壓縮性判斷是否延伸。")
                    st.caption("分層表逐層列出應力影響係數、應力增量及主固結沉陷；總沉陷為各層沉陷量加總。若提供 Stress_factor（0–1），該層會優先採用輸入值；請僅填入經核對的 USACE 範例／圖表或獨立應力分析值，空白則依上方 Boussinesq／2:1 方法計算。")
                else:
                    if zc < Hc/2.0 - 1e-9:
                        raise ValueError("單一壓縮層頂面位於基礎底以上；請使 z ≥ H/2，或改用多層 CSV 正確描述層界。")
                    stress_ratio_clay4=((qB_calc*qL_calc)/((qB_calc+zc)*(qL_calc+zc)) if stress_method_clay4=='2:1'
                        else boussinesq_rectangular_center_factor(qB_calc,qL_calc,zc))
                    depth_review_clay4=consolidation_influence_depth_review(
                        footing_width_m=qB_calc,footing_length_m=qL_calc,
                        profile_bottom_m=zc+Hc/2.0,stress_method=stress_method_clay4)
                    for _depth_warning in depth_review_clay4.get("warnings", []): st.warning(_depth_warning)
                    st.caption(f"單層壓縮範圍底深 {depth_review_clay4['profile_bottom_m']:.2f} m；USACE 最低影響深度 {depth_review_clay4['minimum_influence_depth_m']:.2f} m；底界估算 Iσ={depth_review_clay4['bottom_stress_factor']:.3f}。若下伏仍有可壓縮土層，請改用多層 CSV 納入。")
                    r=consolidation_allowable_pressure(target_settlement_mm=target4,footing_pressure_factor=stress_ratio_clay4,
                        layer_thickness_m=Hc,initial_void_ratio=e0,compression_index=Cc,recompression_index=Cr,
                        initial_effective_stress_kpa=sig0,preconsolidation_stress_kpa=sigp,
                        max_pressure_kpa=max_clay_q,stress_method=stress_method_clay4)
                    qa_clay_settlement=r['qa_primary_consolidation_kpa']
                    st.write(f"應力影響係數 = {stress_ratio_clay4:.3f} ｜ 壓縮層中點應力增量 Δσ = {r['delta_sigma_mid_kpa']:.2f} kPa ｜ 預估主固結沉陷 = {r['settlement_mm']:.2f} mm")
                    st.caption(f"固結狀態：{r['regime']}；最終有效應力 = {r['final_effective_stress_kpa']:.2f} kPa。")
                qa_clay_final=min(qa_clay_settlement,qcap_clay4) if qcap_clay4>0 else qa_clay_settlement
                st.metric("沉陷＋承載力控制容許接觸壓力（淨值）",f"{qa_clay_final:.1f} kPa")
                if r['search_limit_reached'] and qcap_clay4>0 and qcap_clay4<=5000:
                    st.caption("最終淨容許壓力受模組五 qa,net 承載力上限控制。")
                elif r['search_limit_reached']:
                    st.warning("5,000 kPa 搜尋上限內仍未達容許沉陷量，結果受搜尋上限控制，請檢查輸入。")
                st.info("若要套用模組五承載力限制，請輸入模組五的 qa,net；兩模組需使用相同基礎尺寸、埋深、地下水與地層條件。未輸入時僅為主固結沉陷控制值。")
                if stress_method_clay4=='2:1':
                    st.warning("2:1 應力擴散法僅供初估；USACE 2025 指出其在方形基礎且 z<1.5B 時可能低估垂直應力。正式設計優先採 Boussinesq 彈性解或分層分析。")
                else:
                    st.caption("Boussinesq 應力解假設均布矩形荷載作用於均質彈性半空間；仍需搭配正確分層參數與有效應力剖面。")
    
                time4=None
                multi_time4=None
                primary_layers_time4=None
                primary_total4=None
                sec4=None
                with st.expander("主固結時間速率與次壓縮（選填）",expanded=False):
                    if layers_text4.strip():
                        st.caption("多層模式會先以最終控制淨壓力 qa,net 重新計算各層主固結沉陷，再逐層套用各自 Cv 與排水路徑，並在同一經過時間下加總。各層 Cv 應依該層最終有效垂直應力 σ′zf 選取。這是各層獨立一維固結的工程估算，不是完整層間耦合分析。Drainage=double 僅能用於該層頂、底兩面均有實際有效排水邊界的情況；相鄰黏土層界面不可自動視為排水面。連續黏土層且無砂層排水界面時，本模式不能完整描述層間孔隙水壓與流量連續，結果只可作初步估算。")
                        try:
                            layer_rows_time4=pd.read_csv(StringIO(layers_text4)).to_dict("records")
                            primary_layers_time4=consolidation_settlement_layers(
                                layers=layer_rows_time4,footing_width_m=qB_calc,
                                footing_length_m=qL_calc,net_pressure_kpa=qa_clay_final,
                                stress_method=stress_method_clay4)
                            time_template_rows4=[]
                            for i,row in enumerate(primary_layers_time4["layer_results"],1):
                                time_template_rows4.append({
                                    "Layer":row.get("Layer",i),
                                    "Cv_m2_per_day":"",
                                    "Drainage":"",
                                    "Hdr_m":"",
                                    "C_alpha":"",
                                    "e_p":"",
                                    "t1_days":"",
                                })
                            time_template4=pd.DataFrame(time_template_rows4).to_csv(index=False)
                            time_layer_key4="_".join(str(row.get("Layer",i)) for i,row in enumerate(primary_layers_time4["layer_results"],1))
                            time_params_text4=st.text_area(
                                "逐層固結時間參數 CSV（Cv 必填；Drainage 填 single/double，或直接填 Hdr_m）",
                                value=time_template4,height=170,
                                key="m4c_multi_time_params_"+time_layer_key4,
                                help="C_alpha 為無因次小數（例如 0.008=0.8%/log cycle；USACE 表 3-12 的百分比值須除以 100）。C_alpha、e_p 為選填次壓縮參數；C_alpha>0 時必須填 e_p。t1_days 可留白，系統會以 U=99.4%（Tv≈2.0）估算，但正式設計宜用固結試驗判讀值。")
                            rt_ma,rt_mb=st.columns(2)
                            with rt_ma:
                                multi_u_target4=st.number_input("全層加權平均目標固結度 U [%]",min_value=1.0,max_value=99.9,value=90.0,step=1.0,key="m4c_multi_u")
                            with rt_mb:
                                multi_elapsed_years4=st.number_input("共同載重後經過時間 [年]",min_value=0.0,max_value=200.0,value=1.0,step=0.5,key="m4c_multi_elapsed")
                            if time_params_text4.strip():
                                time_params4=pd.read_csv(StringIO(time_params_text4)).to_dict("records")
                                params_ready4=True
                                for row in time_params4:
                                    cv_value=row.get("Cv_m2_per_day")
                                    drainage_raw=row.get("Drainage")
                                    drainage_missing=(drainage_raw is None or pd.isna(drainage_raw) or str(drainage_raw).strip()=="")
                                    hdr_value=row.get("Hdr_m")
                                    if cv_value is None or pd.isna(cv_value) or str(cv_value).strip()=="":
                                        params_ready4=False
                                    if drainage_missing and (hdr_value is None or pd.isna(hdr_value) or str(hdr_value).strip()==""):
                                        params_ready4=False
                                if params_ready4:
                                    multi_cv_context4=(
                                        layers_text4,float(qa_clay_final),float(qB_calc),float(qL_calc),
                                        stress_method_clay4,
                                        tuple((str(row.get("Layer")),float(row["Depth_center_m"]),
                                            float(row["Thickness_m"]),float(row["Stress_factor"]),
                                            float(row["Delta_sigma_kPa"]),float(row["Settlement_mm"]))
                                            for row in primary_layers_time4["layer_results"]),
                                        tuple((str(row.get("Layer")),str(row.get("Cv_m2_per_day")),
                                            str(row.get("Drainage")),str(row.get("Hdr_m")))
                                            for row in time_params4),
                                    )
                                    multi_cv_confirmed4=st.checkbox(
                                        "已確認每層 Cv 依該層最終有效應力選取，且 Drainage／Hdr 符合實際排水邊界",
                                        value=False,
                                        key=_context_confirmation_key4("m4c_multi_cv_confirm",*multi_cv_context4))
                                    if multi_cv_confirmed4:
                                        multi_time4=consolidation_time_rate_layers(
                                            layer_results=primary_layers_time4["layer_results"],
                                            layer_time_parameters=time_params4,
                                            target_degree_percent=multi_u_target4,
                                            elapsed_days=multi_elapsed_years4*365.25)
                                        layer_time_display4=pd.DataFrame(multi_time4["layer_results"]).copy()
                                        if "degree_at_elapsed_percent" in layer_time_display4.columns:
                                            layer_time_display4["degree_at_elapsed_percent"]=layer_time_display4[
                                                "degree_at_elapsed_percent"
                                            ].map(_consolidation_degree_label4)
                                            layer_time_display4=layer_time_display4.rename(
                                                columns={"degree_at_elapsed_percent":"目前固結度 U"}
                                            )
                                        st.dataframe(layer_time_display4,hide_index=True,use_container_width=True)
                                        mtc1,mtc2,mtc3=st.columns(3)
                                        with mtc1:
                                            st.metric("全層加權平均達標時間",f"{multi_time4['time_to_target_years']:.2f} 年")
                                        with mtc2:
                                            st.metric("目前全層平均固結度",("趨近 100%（有限時間未達）" if multi_time4["average_degree_at_elapsed_percent"]>=99.95 else f"{multi_time4['average_degree_at_elapsed_percent']:.1f}%"))
                                        with mtc3:
                                            st.metric("目前主固結＋次壓縮沉陷",f"{multi_time4['total_settlement_at_elapsed_mm']:.2f} mm")
                                        st.caption(f"最終主固結沉陷 {multi_time4['ultimate_primary_settlement_mm']:.2f} mm；目前主固結 {multi_time4['primary_settlement_at_elapsed_mm']:.2f} mm；目前次壓縮 {multi_time4['secondary_settlement_at_elapsed_mm']:.2f} mm。")
                                        st.caption(multi_time4["limitations"])
                                    else:
                                        st.info("逐層時間預測尚未計算：請先確認各層 Cv 的最終有效應力依據與實際排水邊界。")
                                else:
                                    st.info("請為每一層填入 Cv_m2_per_day，並指定 Drainage=single/double 或提供 Hdr_m；C_alpha、e_p、t1_days 僅在需要次壓縮時填寫。")
                        except Exception as multi_time_exc:
                            st.error(f"多層固結時間／次壓縮估算失敗：{multi_time_exc}")
                    else:
                        st.caption("依 USACE EM 1110-1-1905（2025）第 7-18、7-19 節；U–Tv 採圖 7-16 表列點線性內插。Cv 應由固結試驗或現地試驗取得，並依最終有效垂直應力 σ′zf 選用；預設 0.005 m²/day 僅為示範值，未確認前不會計算時間預測。此處以單一均質壓縮層作一維估算。")
                        rt_a,rt_b,rt_c=st.columns(3)
                        with rt_a:
                            cv4=st.number_input("固結係數 Cv [m²/day]",min_value=0.000001,max_value=10.0,value=0.005,format="%.6f",key="m4c_cv")
                            drainage4=st.selectbox("排水條件",["double","single"],format_func=lambda x:"雙向排水（Hdr=H/2）" if x=="double" else "單向排水（Hdr=H）",key="m4c_drainage")
                            cv_final_effective_stress4=(float(sig0)+float(qa_clay_final)*float(stress_ratio_clay4))
                            cv_confirmation_context4=(float(cv4),cv_final_effective_stress4)
                            cv_confirmed4=st.checkbox(
                                "已依最終有效應力及固結／現地試驗確認 Cv",
                                value=False,
                                key=_context_confirmation_key4("m4c_cv_confirmed",*cv_confirmation_context4))
                            st.caption(f"Cv 核對所依據的最終有效垂直應力 σ′zf={cv_final_effective_stress4:.2f} kPa；修改 Cv 或 σ′zf 後須重新確認。")
                        with rt_b:
                            u_target4=st.number_input("目標平均固結度 U [%]",min_value=1.0,max_value=99.4,value=90.0,step=1.0,key="m4c_u")
                            elapsed_years4=st.number_input("載重後經過時間 [年]",min_value=0.0,max_value=100.0,value=1.0,step=0.5,key="m4c_elapsed")
                        with rt_c:
                            calc_secondary4=st.checkbox("另估次壓縮沉陷",value=False,key="m4c_secondary")
                            ca4=st.number_input("次壓縮指數 Cα（無因次）",min_value=0.0,max_value=0.5,value=0.01,step=0.001,format="%.4f",key="m4c_ca",disabled=not calc_secondary4,help="輸入無因次小數；例如 0.008 代表 0.8%/log cycle。預設 0.01 僅為起始參考，不是通用設計值。")
                        st.caption("USACE 2025 表 3-12（百分比／log cycle，輸入時須除以 100）：<0.002 極低、0.004 低、0.008 中、0.016 高、0.032 很高、>0.064 極高。Cα 會隨有效應力變化，優先採接近現地最終有效應力的固結試驗值；無試驗時，表 3-13 的 Cα/Cc 相關值可作初估（無機黏土／粉土約 0.025–0.06，有機土／泥炭約 0.04–0.10），不可視為場址實測值。")
                        try:
                            representative_H4=Hc
                            primary_at_final_pressure4=consolidation_settlement_1d(
                                layer_thickness_m=Hc,initial_void_ratio=e0,
                                compression_index=Cc,recompression_index=Cr,
                                initial_effective_stress_kpa=sig0,
                                preconsolidation_stress_kpa=sigp,
                                stress_increase_kpa=qa_clay_final*stress_ratio_clay4)
                            primary_total4=float(primary_at_final_pressure4["settlement_mm"])
                            st.caption(f"時間速率與次壓縮採用最終控制淨壓力 qa,net={qa_clay_final:.2f} kPa 對應的主固結沉陷 {primary_total4:.2f} mm；若模組五承載力上限控制，已重新計算，不沿用容許沉陷目標值。")
                            if cv_confirmed4:
                                if calc_secondary4:
                                    ep_source4=st.radio("主固結完成時孔隙比 ep 來源",["依本次主固結沉陷反算（初估）","使用固結試驗值"],horizontal=True,key="m4c_ep_source")
                                    ep_valid4=True
                                    if ep_source4=="依本次主固結沉陷反算（初估）":
                                        try:
                                            ep4=estimate_void_ratio_at_primary_end(initial_void_ratio=e0,layer_thickness_m=representative_H4,primary_settlement_mm=primary_total4)
                                            st.caption(f"依一維體積關係 ep=e0−(δc/H)(1+e0) 反算，初估 ep={ep4:.4f}；若有固結試驗 t100 時的孔隙比，應改採試驗值。")
                                        except ValueError as ep_error4:
                                            st.error(f"{ep_error4}；請改用固結試驗值，或檢查土層厚度與沉陷輸入。")
                                            ep_valid4=False
                                            ep4=0.0
                                    else:
                                        ep4=st.number_input("固結試驗 t100 時孔隙比 ep",min_value=0.0,max_value=3.0,value=float(e0),step=0.01,key="m4c_ep_lab")
                                time4=consolidation_time_rate(primary_settlement_mm=primary_total4,
                                    layer_thickness_m=representative_H4,cv_m2_per_day=cv4,
                                    target_degree_percent=u_target4,elapsed_days=elapsed_years4*365.25,
                                    drainage=drainage4)
                                degree_label4=_consolidation_degree_label4(time4["degree_at_elapsed_percent"])
                                st.write(f"達到 U={u_target4:.1f}% 預估需時 **{time4['time_to_target_years']:.2f} 年**；目前 {elapsed_years4:.2f} 年時 U≈{degree_label4}，主固結沉陷≈{time4['primary_settlement_at_elapsed_mm']:.2f} mm。")
                                st.caption(f"排水距離 Hdr={time4['drainage_path_m']:.3f} m；Tv={time4['time_factor_target']:.4f}。")
                                if calc_secondary4:
                                    t100_est4=consolidation_time_rate(primary_settlement_mm=primary_total4,
                                        layer_thickness_m=representative_H4,cv_m2_per_day=cv4,
                                        target_degree_percent=99.4,drainage=drainage4)
                                    st.caption(f"未提供固結試驗 t100 時，先以 USACE 圖 7-16 的 U=99.4%（Tv≈2.0）估算 t1；此值只是近似，正式分析應以試驗判讀 t100 取代。估算 t1≈{t100_est4['time_to_target_years']:.2f} 年。")
                                    t1_years4=st.number_input("次壓縮起算時間 t1 [年]",min_value=0.001,max_value=100.0,value=min(100.0,max(0.01,t100_est4['time_to_target_years'])),step=0.1,key="m4c_t1")
                                    t2_years4=st.number_input("次壓縮計算終止時間 t2 [年]",min_value=0.01,max_value=200.0,value=max(50.0,t1_years4+0.01),step=1.0,key="m4c_t2")
                                    if ep_valid4:
                                        sec4=secondary_compression_settlement(layer_thickness_m=representative_H4,
                                            secondary_compression_index=ca4,void_ratio_at_primary_end=ep4,
                                            time_start_days=t1_years4*365.25,time_end_days=t2_years4*365.25)
                                        st.write(f"次壓縮沉陷 δs ≈ **{sec4['secondary_settlement_mm']:.2f} mm**；代表層長期總沉陷（最終主固結＋次壓縮）≈ **{primary_total4+sec4['secondary_settlement_mm']:.2f} mm**。")
    
                            else:
                                st.warning("Cv 目前仍是示範預設值 0.005 m²/day，尚未確認其對應最終有效應力與試驗資料；因此不計算固結時間速率或次壓縮。請先確認 Cv 後再啟用預測。")
                        except Exception as time_exc:
                            st.error(f"固結時間／次壓縮估算失敗：{time_exc}")
                immediate4=None
                q_im4=None
                include_immediate_stage4=False
                with st.expander("黏土即時／彈性沉陷（選填）",expanded=False):
                    st.caption("USACE 2025 指出飽和黏土即時沉陷通常相對主固結較小，常可忽略；若需估算，可用工作應變範圍的 Es 作簡化彈性半空間估算。")
                    im_a,im_b,im_c=st.columns(3)
                    with im_a:
                        q_im4=st.number_input("實際淨接觸壓力 qnet [kPa]",min_value=0.0,max_value=20000.0,value=float(min(20000.0,max(0.0,qa_clay_final))),step=5.0,key="m4c_q_im")
                        es_im4=st.number_input("土壤彈性模數 Es [MPa]",min_value=0.01,max_value=1000.0,value=10.0,step=0.5,key="m4c_es_im")
                    with im_b:
                        nu_im4=st.number_input("蒲松比 ν",min_value=0.0,max_value=0.5,value=0.5,step=0.05,key="m4c_nu_im")
                        ip_im4=st.selectbox("沉陷影響係數 Ip（近似）",[
                            ("rigid_square",0.82,"方形剛性基礎"),
                            ("rigid_rectangle_2",1.20,"長方形剛性基礎 L/B≈2"),
                            ("rigid_strip",2.00,"條形剛性基礎"),
                            ("flexible_center_square",1.122,"方形柔性基礎中心")],
                            format_func=lambda x:x[2]+"（"+str(x[1])+"）",key="m4c_ip_im")
                    with im_c:
                        st.warning("Es 預設 10 MPa 僅供示範運算，不是建議設計值。請以工作應變範圍的試驗或經場址校正的相關式取代；不可直接把 SPT N 值當成 Es。若無可靠 Es，請不要採用此即時沉陷數值。")
                    include_immediate_stage4=st.checkbox(
                        "將此即時／彈性沉陷納入施工階段總沉陷（已確認 Es 與載重條件適用）",
                        value=False,key="m4c_include_immediate_stage")
                    try:
                        immediate4=immediate_elastic_settlement(net_pressure_kpa=q_im4,
                            footing_width_m=qB_calc,soil_modulus_mpa=es_im4,
                            poisson_ratio=nu_im4,influence_factor=ip_im4[1])
                        st.metric("即時／彈性沉陷 δi",f"{immediate4['immediate_settlement_mm']:.2f} mm")
                        st.caption(immediate4['method']+"；"+immediate4['limitations'])
                        if layers_text4.strip():
                            primary_for_total4=consolidation_settlement_layers(
                                layers=pd.read_csv(StringIO(layers_text4)).to_dict("records"),
                                footing_width_m=qB_calc,footing_length_m=qL_calc,
                                net_pressure_kpa=q_im4,stress_method=stress_method_clay4)
                            primary_for_total_mm4=float(primary_for_total4["settlement_mm"])
                            for _total_warning4 in primary_for_total4.get("warnings", []):
                                st.warning(_total_warning4)
                        else:
                            primary_for_total4=consolidation_settlement_1d(
                                layer_thickness_m=Hc,initial_void_ratio=e0,
                                compression_index=Cc,recompression_index=Cr,
                                initial_effective_stress_kpa=sig0,
                                preconsolidation_stress_kpa=sigp,
                                stress_increase_kpa=q_im4*stress_ratio_clay4)
                            primary_for_total_mm4=float(primary_for_total4["settlement_mm"])
                        st.metric("同一 qnet 下即時＋主固結沉陷",
                                  f"{immediate4['immediate_settlement_mm']+primary_for_total_mm4:.2f} mm")
                        st.caption(f"主固結 {primary_for_total_mm4:.2f} mm + 即時／彈性 {immediate4['immediate_settlement_mm']:.2f} mm；採相同 qnet={q_im4:.2f} kPa 重新計算；不含次壓縮與開挖回彈。即時項採均質彈性半空間近似，若分層剛度差異顯著，合計僅供初估。")
                        if q_im4>qa_clay_final+1e-6:
                            st.warning(f"目前輸入 qnet={q_im4:.2f} kPa 高於前述沉陷／承載力控制值 {qa_clay_final:.2f} kPa；合計沉陷僅反映該輸入荷載，不代表符合容許值。")
                    except Exception as immediate_exc:
                        st.error(f"即時沉陷估算失敗：{immediate_exc}")
                with st.expander("多重荷載疊加／大面積填土（逐層 Δσz）",expanded=False):
                    st.caption("適用於相鄰基礎、獨立基礎＋連續基礎、填土＋基礎等多重荷載。Depth_center_m 以你選定的剖面基準面向下量測（例如基礎底或填土底）。請先依 USACE 第 6 章完成各荷載的應力分布與疊加，再輸入每層合計 Δσz；本區只計算固結沉陷，不會自行推算荷載幾何或反算 qa。")
                    super_layers_text4=st.text_area(
                        "逐層總應力增量 CSV（kPa；必須是所有荷載疊加後的總 Δσz）",
                        value="",height=130,key="m4c_superposition_layers",
                        placeholder=(
                            "Layer,Depth_center_m,Thickness_m,e0,Cc,Cr,Sigma0_kPa,SigmaP_kPa,Delta_sigma_kPa\n"
                            "1,1.0,2.0,0.8,0.30,0.05,60,100,25\n"
                            "2,3.0,2.0,0.9,0.40,0.06,100,150,18"
                        ))
                    super_target4=st.number_input(
                        "主固結沉陷比較目標 [mm]",min_value=1.0,max_value=200.0,
                        value=float(target4),step=1.0,key="m4c_superposition_target")
                    if super_layers_text4.strip():
                        try:
                            super_rows4=pd.read_csv(StringIO(super_layers_text4)).to_dict("records")
                            super_result4=consolidation_settlement_layers_from_stress_profile(layers=super_rows4)
                            st.dataframe(pd.DataFrame(super_result4["layer_results"]),hide_index=True,use_container_width=True)
                            st.metric("多重荷載下總主固結沉陷",f"{super_result4['settlement_mm']:.2f} mm")
                            for _profile_warning in super_result4.get("warnings", []): st.warning(_profile_warning)
                            if super_result4["settlement_mm"]>super_target4:
                                st.warning("計算沉陷高於目前設定的比較目標；這不是自動的承載力或整體安全判定。")
                            else:
                                st.info("目前計算沉陷低於設定的比較目標；仍須另行完成承載力、差異沉陷及施工階段檢核。")
                            if qcap_clay4>0:
                                st.warning("此模式使用逐層總 Δσz，不能直接反推單一基礎 qa,net；模組五承載力上限未套用，請另行檢核。")
                            st.caption(super_result4["limitations"])
                        except Exception as super_exc:
                            st.error(f"多重荷載逐層固結估算失敗：{super_exc}")
                    else:
                        st.info("請貼上逐層資料；每一列的 Delta_sigma_kPa 必須是所有荷載完成疊加後的總應力增量。")
                rebound4=None
                with st.expander("開挖回彈與基礎再壓縮（選填）",expanded=False):
                    st.caption("依 USACE 2025 第 7-15 節／表 7-10。若有各層 oedometer e-log-p 曲線，優先輸入逐層 e0、e_exc、e_final；單一 Cr/Cc 模式僅為理想化初估。")
                    rebound_mode4=st.radio("計算資料型式",["逐層 e-log-p 試驗孔隙比","單層 Cr/Cc 理想化"],horizontal=True,key="m4c_rebound_mode")
                    if rebound_mode4=="逐層 e-log-p 試驗孔隙比":
                        rebound_layers_text4=st.text_area(
                            "逐層 e-log-p CSV（有效應力單位 kPa；厚度單位 m）",
                            value="",height=120,key="m4c_rebound_layers",
                            placeholder=(
                                "Layer,rebound_thickness_m,recompression_thickness_m,initial_effective_stress_kpa,excavation_effective_stress_kpa,final_effective_stress_kpa,e0,e_exc,e_final\n"
                                "2,2.4384,1.8288,51.7,9.6,135.0,0.947,0.964,0.805\n"
                                "3,4.2672,2.4384,78.5,55.6,79.4,0.991,0.999,0.983"
                            ))
                        if rebound_layers_text4.strip():
                            try:
                                rebound_rows4=pd.read_csv(StringIO(rebound_layers_text4)).to_dict("records")
                                rebound4=excavation_rebound_recompression_layers(layers=rebound_rows4)
                                st.dataframe(pd.DataFrame(rebound4["layer_results"]),hide_index=True,use_container_width=True)
                                st.metric("開挖回彈（隆起）",f"{abs(rebound4['rebound_mm']):.2f} mm")
                                st.metric("基礎再壓縮沉陷",f"{rebound4['recompression_settlement_mm']:.2f} mm")
                                st.metric("回彈後淨垂直位移（正值為沉陷）",f"{rebound4['net_settlement_mm']:.2f} mm")
                                st.caption(rebound4["limitations"])
                            except Exception as rebound_exc:
                                st.error(f"逐層 e-log-p 回彈／再壓縮估算失敗：{rebound_exc}")
                        else:
                            st.info("請貼上各壓縮層的試驗曲線讀值；沒有 e-log-p 資料時，請改用單層 Cr/Cc 理想化模式。")
                    else:
                        re_a,re_b=st.columns(2)
                        with re_a:
                            sigma_exc4=st.number_input("開挖／降水後有效應力 σ′exc [kPa]",min_value=0.1,max_value=5000.0,value=float(max(0.1,sig0*0.6)),step=5.0,key="m4c_sigma_exc")
                        with re_b:
                            sigma_final4=st.number_input("基礎載重後最終有效應力 σ′f [kPa]",min_value=0.1,max_value=10000.0,value=float(max(0.1,sig0*1.2)),step=5.0,key="m4c_sigma_final")
                        try:
                            rebound4=excavation_rebound_recompression(layer_thickness_m=Hc,
                                initial_void_ratio=e0,compression_index=Cc,recompression_index=Cr,
                                initial_effective_stress_kpa=sig0,preconsolidation_stress_kpa=sigp,
                                excavation_effective_stress_kpa=sigma_exc4,
                                final_effective_stress_kpa=sigma_final4)
                            st.write(f"開挖回彈（隆起）≈ **{abs(rebound4['rebound_mm']):.2f} mm**；基礎再壓縮沉陷≈ **{rebound4['recompression_settlement_mm']:.2f} mm**。")
                            st.metric("回彈後淨垂直位移（正值為沉陷）",f"{rebound4['net_settlement_mm']:.2f} mm")
                            st.caption(rebound4['regime']+"；"+rebound4['limitations'])
                            if layers_text4.strip():
                                st.warning("目前此模式仍以單層代表參數估算；多層地層應使用逐層 e-log-p 模式。")
                        except Exception as rebound_exc:
                            st.error(f"開挖回彈／再壓縮估算失敗：{rebound_exc}")
                # Combine only compatible, non-overlapping construction-stage components.
                st.markdown("**施工階段總沉陷組合**")
                immediate_for_stage4=0.0
                immediate_included_stage4=False
                if immediate4 is not None and include_immediate_stage4:
                    if abs(float(q_im4)-float(qa_clay_final))<=1e-6:
                        immediate_for_stage4=float(immediate4["immediate_settlement_mm"])
                        immediate_included_stage4=True
                    else:
                        st.warning("即時沉陷所用 qnet 與本模組控制 qa,net 不同；為避免不同荷載狀態混加，以下施工階段合計不納入即時沉陷。")
                elif immediate4 is not None:
                    st.info("即時／彈性沉陷尚未勾選納入施工階段總量；目前只顯示單項估算，不會自動把預設 Es=10 MPa 加進總沉陷。")
                try:
                    if rebound4 is not None:
                        stage_total4=combine_settlement_stage_movements(
                            excavation_rebound_mm=rebound4["rebound_mm"],
                            post_excavation_recompression_mm=rebound4["recompression_settlement_mm"])
                        st.metric("開挖回彈＋開挖後再壓縮淨位移",
                                  f"{stage_total4['total_settlement_mm']:.2f} mm")
                        st.caption(
                            f"開挖回彈 {stage_total4['excavation_rebound_mm']:.2f} mm"
                            f"＋開挖後再壓縮 {stage_total4['post_excavation_recompression_mm']:.2f} mm"
                            "。再壓縮已包含開挖後載重造成的主壓縮，不可再加上前述由開挖前狀態計算的主固結；此合計不含即時沉陷與次壓縮。"
                        )
                        if immediate4 is not None:
                            st.info("即時／彈性沉陷另行顯示但未併入此合計：目前無法由 e-log-p 輸入確認其 qnet 與各層 σ′exc→σ′f 的載重增量一致，不將不同應力路徑混加。")
                        st.warning("目前時間速率／次壓縮區是未套用開挖卸載路徑的另一種分析；其主固結與次壓縮結果不可直接加到本開挖階段合計。")
                    else:
                        if layers_text4.strip():
                            if primary_layers_time4 is None:
                                primary_layers_time4=consolidation_settlement_layers(
                                    layers=pd.read_csv(StringIO(layers_text4)).to_dict("records"),
                                    footing_width_m=qB_calc,footing_length_m=qL_calc,
                                    net_pressure_kpa=qa_clay_final,stress_method=stress_method_clay4)
                            primary_final_stage4=float(sum(
                                row["Settlement_mm"] for row in primary_layers_time4["layer_results"]))
                            secondary_stage4=(float(multi_time4["secondary_settlement_at_elapsed_mm"])
                                if multi_time4 is not None else 0.0)
                            if multi_time4 is not None:
                                current_stage4=combine_settlement_stage_movements(
                                    immediate_settlement_mm=immediate_for_stage4,
                                    primary_settlement_mm=multi_time4["primary_settlement_at_elapsed_mm"],
                                    secondary_settlement_mm=multi_time4["secondary_settlement_at_elapsed_mm"])
                                current_stage_label4=(
                                    "目前即時＋主固結＋次壓縮總沉陷"
                                    if immediate_included_stage4 else
                                    "目前主固結＋次壓縮（未納入即時沉陷）")
                                st.metric(current_stage_label4,
                                          f"{current_stage4['total_settlement_mm']:.2f} mm")
                            final_stage4=combine_settlement_stage_movements(
                                immediate_settlement_mm=immediate_for_stage4,
                                primary_settlement_mm=primary_final_stage4,
                                secondary_settlement_mm=secondary_stage4)
                            if multi_time4 is not None:
                                final_stage_label4=(
                                    "最終主固結＋目前次壓縮＋即時沉陷"
                                    if immediate_included_stage4 else
                                    "最終主固結＋目前次壓縮（未納入即時沉陷）")
                                stage_time_caption4=(
                                    "多層模式的目前總沉陷採共同經過時間下各層主固結與次壓縮加總；"
                                    "此數值將主固結改採最終值，次壓縮仍採所輸入經過時間。"
                                )
                            else:
                                final_stage_label4=(
                                    "最終主固結＋即時沉陷（未計次壓縮）"
                                    if immediate_included_stage4 else
                                    "最終主固結（未計次壓縮與時間效應）")
                                stage_time_caption4=(
                                    "尚未提供完整逐層 Cv／排水邊界參數，因此此處只顯示最終主固結；"
                                    "未計入次壓縮或時間效應。"
                                )
                            st.metric(final_stage_label4,
                                      f"{final_stage4['total_settlement_mm']:.2f} mm")
                            st.caption(
                                stage_time_caption4
                                + ("已納入經確認的即時沉陷。" if immediate_included_stage4 else "未納入即時沉陷。")
                            )
                        else:
                            if primary_total4 is None:
                                primary_at_stage4=consolidation_settlement_1d(
                                    layer_thickness_m=Hc,initial_void_ratio=e0,
                                    compression_index=Cc,recompression_index=Cr,
                                    initial_effective_stress_kpa=sig0,
                                    preconsolidation_stress_kpa=sigp,
                                    stress_increase_kpa=qa_clay_final*stress_ratio_clay4)
                                primary_total4=float(primary_at_stage4["settlement_mm"])
                            secondary_stage4=float(sec4["secondary_settlement_mm"]) if sec4 is not None else 0.0
                            final_stage4=combine_settlement_stage_movements(
                                immediate_settlement_mm=immediate_for_stage4,
                                primary_settlement_mm=primary_total4,
                                secondary_settlement_mm=secondary_stage4)
                            if sec4 is not None:
                                final_stage_label4=(
                                    "最終主固結＋次壓縮至 t2＋即時沉陷"
                                    if immediate_included_stage4 else
                                    "最終主固結＋次壓縮至 t2（未納入即時沉陷）")
                                secondary_caption4=(
                                    f"次壓縮 {final_stage4['secondary_settlement_mm']:.2f} mm，"
                                    "計算期間為輸入的 t1 至 t2。"
                                )
                            else:
                                final_stage_label4=(
                                    "最終主固結＋即時沉陷（未計次壓縮）"
                                    if immediate_included_stage4 else
                                    "最終主固結（未計次壓縮）")
                                secondary_caption4="未啟用或未完成有效次壓縮參數，未計入次壓縮。"
                            st.metric(final_stage_label4,
                                      f"{final_stage4['total_settlement_mm']:.2f} mm")
                            st.caption(
                                f"最終主固結 {final_stage4['primary_settlement_mm']:.2f} mm；"
                                + (f"即時／彈性 {final_stage4['immediate_settlement_mm']:.2f} mm；"
                                   if immediate_included_stage4 else "即時／彈性沉陷未納入；")
                                + secondary_caption4
                            )
                except Exception as stage_exc4:
                    st.error(f"施工階段總沉陷組合失敗：{stage_exc4}")
                st.warning("此方法的主要成果為一維主固結沉陷；黏土即時沉陷通常相對較小，仍應依土層排水狀態與剛度判斷。時間速率、次壓縮及開挖回彈可於上方選填區估算。σ′0、σ′p、Cc、Cr、e0、Cv、Cα 應優先採代表性試驗資料。")
            except Exception as exc:
                logging.exception("Unhandled application calculation error")
                st.error(f"黏土主固結估算失敗：{exc}")
    
        with st.expander("差異沉陷／角變量檢核（兩位置比較）",expanded=False):
            st.caption("將兩個位置各自計算得到的總沉陷量填入；本工具計算沉陷差與角變量，不擅自判定通過／不通過，容許值須依結構型式及適用規範選定。")
            da,db,ds=st.columns(3)
            with da: settle_a4=st.number_input("位置 A 總垂直位移 [mm]（向下正、回彈／隆起負）",-1000.0,1000.0,20.0,1.0,key="m4_diff_a")
            with db: settle_b4=st.number_input("位置 B 總垂直位移 [mm]（向下正、回彈／隆起負）",-1000.0,1000.0,10.0,1.0,key="m4_diff_b")
            with ds: spacing_diff4=st.number_input("兩位置距離 [m]",0.1,1000.0,5.0,0.1,key="m4_diff_spacing")
            try:
                diff4=differential_settlement(settlement_a_mm=settle_a4,
                    settlement_b_mm=settle_b4,spacing_m=spacing_diff4)
                st.metric("差異沉陷量",f"{diff4['differential_settlement_mm']:.2f} mm")
                st.metric("角變量（Δs／L）",f"1/{(1/diff4['angular_distortion']):.0f}" if diff4['angular_distortion']>0 else "0")
                st.caption(f"角變量數值 = {diff4['angular_distortion']:.6f}；請依建築結構型式、跨距及設計規範判讀。")
            except Exception as diff_exc:
                st.error(f"差異沉陷檢核失敗：{diff_exc}")
        with st.expander("計算依據與文獻",expanded=False):
            st.markdown("- [USACE EM 1110-1-1905（2025）：第 6 章應力影響係數／Boussinesq／2:1，第 7-13 節 Burland–Burbidge SPT 沉陷法](https://publibrary.sec.usace.army.mil/api/download?filename=EM+1110-1-1905_Geotechincal+Design+of+Shallow+Foundations+on+Soils_2025+07+22+-+Final.pdf&id=54658636-77d2-48df-f26b-5295a01899a7&preview=true)\n- [Burland & Burbidge (1985)：Settlement of Foundations on Sand and Gravel](https://doi.org/10.1680/iicep.1985.1058)\n- [ASTM D2435/D2435M：一維固結試驗](https://www.astm.org/d2435_d2435m.html)\n- [USACE EM 1110-1-1905（1992）：舊版 Meyerhof SPT 公式](https://www.publications.usace.army.mil/Portals/76/Publications/EngineerManuals/EM_1110-1-1905.pdf)")
