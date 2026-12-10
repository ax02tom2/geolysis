"""Streamlit UI for engineering module 3."""
import streamlit as st
import logging
import hashlib
import re
import pandas as pd
import plotly.graph_objects as go
from io import StringIO
from geolysis_engine import spt_correct, spt_profile


_SPT_REFUSAL_LABELS = {
    # Keep this set aligned with geolysis_engine.spt._profile_bool for Refusal.
    "true", "1", "1.0", "yes", "y", "是", "套用", "refusal",
    "partial penetration", "partial_penetration",
    "拒錘", "拒打", "拒貫", "部分貫入",
}


def _spt_refusal_mask(values):
    """Normalize the refusal labels accepted by the SPT engine for UI warnings."""
    return values.astype(str).str.strip().str.lower().isin(_SPT_REFUSAL_LABELS)


def _normalize_spt_profile_effective_stress(profile):
    """Normalize legacy case variants of the SPT effective-stress CSV column."""
    normalized = profile.copy()
    canonical = "Effective_Stress_KPa"
    if not normalized.columns.is_unique:
        raise ValueError("SPT CSV 欄名重複，請先整理欄位。")
    # pandas appends .1, .2, ... to identical CSV headers. Treat those
    # columns as aliases too, rather than silently accepting the first.
    alias_pattern = re.compile(re.escape(canonical.casefold()) + r"(?:\.\d+)?$")
    aliases = [column for column in normalized.columns
               if alias_pattern.fullmatch(str(column).strip().casefold())]
    if not aliases:
        normalized[canonical] = None
        return normalized

    # Prefer the canonical spelling, but only merge legacy aliases when
    # overlapping values agree. Silent precedence could otherwise hide two
    # conflicting effective-stress profiles and produce a wrong CN correction.
    aliases.sort(key=lambda column: 0 if column == canonical else 1)
    stress = None
    for column in aliases:
        raw = normalized[column]
        converted = pd.to_numeric(raw, errors="coerce")
        nonblank = raw.notna() & raw.astype(str).str.strip().ne("")
        invalid = nonblank & (converted.isna() | converted.isin([float("inf"), -float("inf")]))
        if invalid.any():
            rows = [str(index + 2) for index in normalized.index[invalid][:5]]
            raise ValueError(
                f"SPT CSV 欄位「{column}」含非數字或非有限值有效覆土應力；"
                f"請檢查資料列 {', '.join(rows)}。"
            )
        if stress is None:
            stress = converted
            continue
        overlap = stress.notna() & converted.notna()
        scale = pd.concat([stress.abs(), converted.abs()], axis=1).max(axis=1).clip(lower=1.0)
        conflict = overlap & ((stress - converted).abs() > 1e-9 * scale)
        if conflict.any():
            rows = [str(index + 2) for index in normalized.index[conflict][:5]]
            raise ValueError(
                "SPT CSV 同時提供多個有效覆土應力欄位，但數值不一致："
                f"「{canonical}」與「{column}」在資料列 {', '.join(rows)} "
                "有衝突。請統一欄位數值後再計算。"
            )
        stress = stress.fillna(converted)
    normalized[canonical] = stress
    for column in aliases:
        if column != canonical:
            normalized = normalized.drop(columns=[column])
    return normalized


def _spt_warning_messages(rows):
    """Flatten engine extrapolation warnings and attach depth when available."""
    messages = []
    for row in rows:
        warnings = row.get("warnings") or []
        if isinstance(warnings, str):
            warnings = [warnings]
        depth = row.get("Depth_m")
        prefix = f"深度 {float(depth):g} m：" if depth is not None else ""
        messages.extend(prefix + str(message) for message in warnings if str(message).strip())
    return messages


def render_module_3(expanded=False):
    # ==============================================================================
    # 模組三：SPT 標準貫入試驗全修正
    # ==============================================================================
    with st.expander("🔨 模組三：SPT 標準貫入試驗全修正", expanded):
        st.subheader("🔨 SPT 標準貫入試驗全修正")
        st.caption("N60 = N × CE × CB × CS × CR；(N1)60 = CN × N60。N 值須為標準貫入試驗最後 300 mm 的擊數，拒錘／未貫入須另註記，不可當作一般 N 值。")
        a,b,c=st.columns(3)
        with a:
            n_measured=st.number_input("現場量測 N 值",0,200,18,1,key="m3_n")
            er=st.number_input("錘擊能量比 ETR／ER [%]（依 ASTM D4633 實測或設備紀錄）",20.0,150.0,60.0,1.0,key="m3_er")
            st.caption("尚無能量校正報告時，60% 僅作標準化暫定假設；請取得設備實測 ETR 後更新，不可視為現場實測值。")
            cb_label=st.selectbox("鑽孔直徑（CB）",["65–115 mm（1.00）","150 mm（1.05）","200 mm（1.15）"],index=0,key="m3_cb_label")
            cb={"65–115 mm（1.00）":1.00,"150 mm（1.05）":1.05,"200 mm（1.15）":1.15}[cb_label]
        with b:
            cs_label=st.selectbox(
                "取樣器型式／內襯狀態（CS）",
                [
                    "標準取樣器不設計使用內襯，或已使用正確尺寸內襯（1.00）",
                    "美規取樣器原設計使用內襯，但現場省略（1.10）",
                    "美規取樣器原設計使用內襯，但現場省略（1.20）",
                    "美規取樣器原設計使用內襯，但現場省略（1.30）",
                ],
                index=0,
                key="m3_cs_label",
                help=(
                    "依 USACE EM 1110-1-1905（2025）Table 4-6 Note 2："
                    "取樣器本身不設計使用內襯，或實際裝有正確尺寸內襯，CS=1.00。"
                    "只有原設計需使用內襯的美規取樣器在現場省略內襯時，才採 CS=1.1–1.3；"
                    "此範圍應依實際取樣器型式、設備紀錄及專案採用程序選值，不可僅因現場「沒有內襯」就自動提高。"
                ),
            )
            cs={
                "標準取樣器不設計使用內襯，或已使用正確尺寸內襯（1.00）":1.00,
                "美規取樣器原設計使用內襯，但現場省略（1.10）":1.10,
                "美規取樣器原設計使用內襯，但現場省略（1.20）":1.20,
                "美規取樣器原設計使用內襯，但現場省略（1.30）":1.30,
            }[cs_label]
            st.caption(
                "取樣器若原本就不設計使用內襯，即使現場沒有內襯也應選 CS=1.00；"
                "CS=1.10–1.30 僅適用於原設計需內襯、但現場省略內襯的美規取樣器。"
            )
            rod_len=st.number_input("鑽桿總長（錘擊器至取樣器，含地面突出段）[m]",0.5,60.0,8.0,0.5,key="m3_rod")
            st.caption("CR 依錘擊器至取樣器的鑽桿總長自動採建議值；須包含地面突出段，不是單純地下鑽進深度。仍須依設備型式與採用規範核對。")
            if rod_len>30:
                st.warning("鑽桿長度超過 30 m；USACE EM 1110-1-1905（2025）表 4-6 的 CR 參考範圍為 10–30 m。本工具目前仍以 CR=1.00 延用計算，但此範圍屬表列範圍外推，請依實際設備與採用規範確認。")
        with c:
            soil_behavior=st.selectbox("土層性質",["砂土／非凝聚性土壤","黏土／凝聚性土壤"],key="m3_soil_behavior")
            soil_behavior_code="cohesionless" if soil_behavior.startswith("砂土") else "cohesive"
            cn_method=st.selectbox("覆土壓力修正 CN",["Liao & Whitman","Seed & Idriss","Skempton","不修正"],key="m3_cnmethod",disabled=(soil_behavior_code=="cohesive"))
            needs_cn=(soil_behavior_code=="cohesionless" and cn_method!="不修正")
            sigma_v=st.number_input("有效覆土應力 σ'v [kPa]",1.0,2000.0,95.0,5.0,key="m3_sv",disabled=(not needs_cn))
            if not needs_cn:
                st.caption("本筆為黏土或選擇不套用 CN；有效覆土應力不參與 N60／(N1)60 計算，可不輸入。")
            cn_cap=st.number_input("CN 上限（USACE 2025：最高 2.0；Seed–Idriss 液化法自動不超過 1.7）",1.0,2.0,2.0,0.1,key="m3_cncap")
            st.caption("Liao & Whitman 與 Seed & Idriss 的 CN 基本式均為 √(Pa/σ′v)；兩者在本工具的差別是 Seed & Idriss 液化評估慣例另將 CN 上限限制為 1.7。選擇方法時請依分析目的與採用文獻，不代表兩者是不同的基本公式。")
            dilatancy_allowed=(soil_behavior_code=="cohesionless" and cn_method!="不修正")
            dilatancy=st.checkbox("飽和細砂／粉土位於地下水位以下，且 (N1)60 > 15：套用膨脹修正",value=False,key="m3_dilatancy",disabled=(not dilatancy_allowed))
            if not dilatancy_allowed: dilatancy=False
        refusal_single=st.checkbox("本筆為拒錘／部分貫入（不套用一般 N 值修正）",value=False,key="m3_refusal")
        single_input_signature=(
            float(n_measured),float(er),float(cb),float(cs),float(rod_len),
            soil_behavior_code,cn_method,
            float(sigma_v) if needs_cn else None,float(cn_cap),
            bool(dilatancy),bool(refusal_single),
        )
        if st.session_state.get("m3_single_confirm_signature") != single_input_signature:
            st.session_state["m3_single_confirm"] = False
            st.session_state["m3_single_confirm_signature"] = single_input_signature
        single_confirm=st.checkbox("已確認上方輸入為本次實測／採用資料",key="m3_single_confirm")
        if n_measured>=50 and not refusal_single:
            st.warning("本筆 N 值 ≥50；請回查每 150 mm 擊數與實際貫入量，確認是否已達拒錘／部分貫入條件，不可只把高 N 值視為一般貫入結果。")
        if refusal_single:
            st.warning("拒錘或未達標準貫入深度不能直接當作一般 N 值計算 N60／(N1)60；請保留每段擊數與實際貫入量，另依試驗紀錄判讀。")
            st.session_state.pop("m3_current_n60",None)
            st.session_state.pop("m3_current_n160",None)
        elif single_confirm:
            try:
                if n_measured <= 0:
                    raise ValueError("一般貫入 N 值必須大於 0；若為拒錘／部分貫入請勾選相應選項")
                current=spt_correct(n_measured,er,cb,cs,rod_len,(sigma_v if needs_cn else None),cn_method,cn_cap,
                    soil_behavior=soil_behavior_code,apply_dilatancy=dilatancy)
                for warning_message in _spt_warning_messages([current]):
                    st.warning(warning_message)
                r1,r2,r3=st.columns(3)
                r1.metric("N60",f"{current['N60']:.2f}")
                r2.metric("CN",f"{current['CN']:.3f}")
                r3.metric("(N1)60 最終值",f"{current['N1_60_final']:.2f}")
                if current['CN_cap_applied'] is not None:
                    st.caption(f"本次 CN 實際上限 = {current['CN_cap_applied']:.2f}（Seed & Idriss 液化法自動限制不超過 1.7）。")
                else:
                    st.caption("本筆未套用覆土修正（黏土／選擇不修正），CN 固定為 1.0。")
                st.dataframe(pd.DataFrame([{'修正係數':'CE','值':current['CE']},{'修正係數':'CB','值':current['CB']},{'修正係數':'CS','值':current['CS']},{'修正係數':'CR','值':current['CR']},{'修正係數':'CN','值':current['CN']}]),hide_index=True,use_container_width=True)
                st.session_state['m3_current_n60']=current['N60']
                st.session_state['m3_current_n160']=current['N1_60_final']
            except Exception as exc:
                logging.exception("Unhandled application calculation error")
                st.session_state.pop("m3_current_n60",None)
                st.session_state.pop("m3_current_n160",None)
                st.error(f"SPT 修正失敗：{exc}")
        else:
            st.session_state.pop("m3_current_n60",None)
            st.session_state.pop("m3_current_n160",None)
            st.info("單筆 SPT 尚未確認為本次實測／採用資料；不會產生可供模組四沿用的 N60。")
        st.markdown("**鑽孔逐深度資料（CSV）**")
        st.caption("必要欄位：Depth_m、N。Effective_Stress_KPa 僅在該列為非凝聚性土壤且套用 CN 時必填；黏土、拒錘列或選擇不修正 CN 時可留空。選填 Soil_Behavior（cohesionless／cohesive，逐層土壤行為）、Apply_Dilatancy（true／false，逐點液化評估用膨脹修正）、Burland_Material（standard／fine_sand_silt_saturated／gravel_sandy_gravel，供模組四 Burland–Burbidge 逐點 N60 修正）、Rod_Length_m（錘擊器至取樣器的鑽桿總長，含地面突出段）、Energy_Ratio_pct、Borehole_Factor、Sampler_Factor、Refusal。逐列有填值時優先採用該列資料，空白才沿用上方共用值；黏土列自動不套用 CN，只有明確標記的砂土／粉土列才套用液化評估膨脹修正；Burland_Material 則供模組四獨立採用其砂礫沉陷法修正，不會混用 (N1)60。")
        csv_file=st.file_uploader("上傳逐深度 SPT CSV（UTF-8）",type=['csv'],key='m3_csv_upload')
        csv_text=st.text_area("或貼上 CSV 內容",value="",height=100,key="m3_profile",placeholder="Depth_m,N,Effective_Stress_KPa,Soil_Behavior,Apply_Dilatancy,Burland_Material,Rod_Length_m")
        profile_source_bytes=csv_file.getvalue() if csv_file is not None else csv_text.encode("utf-8")
        profile_source_signature=(hashlib.sha256(profile_source_bytes).hexdigest(),
            float(er),float(cb),float(cs),float(rod_len),soil_behavior_code,
            cn_method,float(cn_cap),bool(dilatancy))
        if st.session_state.get("m3_profile_confirm_signature") != profile_source_signature:
            st.session_state["m3_profile_confirm"] = False
            st.session_state["m3_profile_confirm_signature"] = profile_source_signature
        profile_confirm=st.checkbox("已確認 CSV 為本次鑽孔實測 SPT 資料（不是示範數據）",key="m3_profile_confirm")
        # Clear any previous profile before validating current inputs to prevent stale Module 4 linkage.
        st.session_state.pop("m3_profile_result",None)
        if profile_confirm:
            try:
                prof=pd.read_csv(csv_file) if csv_file is not None else pd.read_csv(StringIO(csv_text))
                required={'Depth_m','N'}
                if required.issubset(prof.columns) and len(prof):
                    if prof[list(required)].isnull().any().any() or (prof['N']<0).any():
                        raise ValueError('CSV 的 Depth_m／N 不可空白，N 不可為負值')
                    if 'Soil_Behavior' not in prof.columns:
                        st.warning("CSV 未提供 Soil_Behavior；本次逐深度剖面會沿用上方單一土壤性質設定。若鑽孔包含砂土與黏土交互層，請加入 Soil_Behavior 欄，逐列填 cohesionless 或 cohesive，避免 CN 修正套用錯誤。")
                        prof['Soil_Behavior']=soil_behavior_code
                    else:
                        prof['Soil_Behavior']=prof['Soil_Behavior'].fillna('').astype(str).str.strip().str.lower().replace('',soil_behavior_code)
                    if 'Refusal' not in prof.columns:
                        prof['Refusal']=False
                    prof=_normalize_spt_profile_effective_stress(prof)
                    row_soil=prof['Soil_Behavior'].astype(str).str.strip().str.lower()
                    refusal_rows=_spt_refusal_mask(prof['Refusal'])
                    needs_stress=(row_soil=='cohesionless') & (cn_method!='不修正') & (~refusal_rows)
                    stress_values=pd.to_numeric(prof['Effective_Stress_KPa'],errors='coerce')
                    if needs_stress.any() and stress_values.loc[needs_stress].isna().any():
                        raise ValueError('套用 CN 的非凝聚性土層必須提供 Effective_Stress_KPa；黏土及拒錘列可留空。')
                    if needs_stress.any() and (stress_values.loc[needs_stress]<=0).any():
                        raise ValueError('套用 CN 的非凝聚性土層 Effective_Stress_KPa 必須大於 0。')
                    dilatancy_rows=(row_soil=='cohesionless') & (~refusal_rows)
                    if dilatancy and dilatancy_rows.any():
                        if (
                            'Apply_Dilatancy' not in prof.columns
                            or prof.loc[dilatancy_rows,'Apply_Dilatancy'].isna().any()
                            or prof.loc[dilatancy_rows,'Apply_Dilatancy'].astype(str).str.strip().eq('').any()
                        ):
                            raise ValueError("逐深度剖面若要套用膨脹修正，所有非凝聚性非拒錘列都必須在 Apply_Dilatancy 欄明確填 true／false；不可將單筆試驗條件套用到整孔所有非凝聚性土層。只有地下水位以下的飽和細砂／粉土且 (N1)60>15 才能標記 true。")
                    rows=prof.to_dict('records')
                    corrected=spt_profile(rows,energy_ratio_pct=er,borehole_factor=cb,sampler_factor=cs,rod_length_m=rod_len,
                        cn_method=cn_method,cn_cap=cn_cap,soil_behavior=soil_behavior_code,apply_dilatancy=dilatancy)
                    for warning_message in _spt_warning_messages(corrected):
                        st.warning(warning_message)
                    out=pd.DataFrame(corrected)
                    st.dataframe(out,use_container_width=True,hide_index=True)
                    plot_out=out.dropna(subset=['N1_60_final'])
                    if len(plot_out):
                        fig=go.Figure(go.Scatter(x=plot_out['N1_60_final'],y=plot_out['Depth_m'],mode='lines+markers',name='(N1)60 最終值'))
                        fig.update_yaxes(autorange='reversed',title='深度 [m]'); fig.update_xaxes(title='(N1)60 最終值')
                        fig.update_layout(height=420,title='SPT 修正值深度剖面')
                        st.plotly_chart(fig,use_container_width=True)
                    if 'Refusal' in out.columns and out['N1_60_final'].isna().any():
                        st.warning("表格中的拒錘／部分貫入列已排除一般 N 值修正與剖面連線；請依原始貫入紀錄個別判讀。")
                    high_n=out['N']>=50
                    refusal_mask=(_spt_refusal_mask(out['Refusal']) if 'Refusal' in out.columns else pd.Series(False,index=out.index))
                    if (high_n & ~refusal_mask).any():
                        st.warning("剖面仍有 N≥50 且未標記 Refusal 的測點；請逐筆核對拒錘／部分貫入紀錄，必要時補上 Refusal 欄位。")
                    st.download_button('下載修正後 SPT CSV',out.to_csv(index=False).encode('utf-8-sig'),'SPT_corrected.csv','text/csv',key='m3_download')
                    st.session_state['m3_profile_result']=out
                else: st.info('請提供 Depth_m、N 兩欄；Effective_Stress_KPa 依土層行為與 CN 修正需求條件式必填。')
            except Exception as exc:
                logging.exception("Unhandled application calculation error")
                st.error(f"逐深度資料檢核失敗：{exc}")
        else:
            st.session_state.pop("m3_profile_result",None)
            if csv_file is not None or csv_text.strip():
                st.warning("已提供 CSV，但尚未確認為本次實測資料；不會計算或提供給模組四沿用。")
            else:
                st.info("尚未提供鑽孔逐深度 SPT CSV；不會使用示範數據或自動建立剖面。")
        st.caption("依 USACE EM 1110-1-1905（2025）：CN 僅建議用於非凝聚性土壤；黏土不作覆土修正，黏土類 CB 採 1.0。一般淺基礎設計可採 CN≤2.0；液化評估常見文獻上限 1.7，應依分析目的選擇。")
        st.info("飽和細砂／粉土的膨脹修正必須在覆土修正後進行，僅適用於地下水位以下且 (N1)60 > 15；粗砂不適用。")
        with st.expander("SPT 修正依據與文獻",expanded=False):
            st.markdown("- [USACE EM 1110-1-1905（2025）：Geotechnical Design of Shallow Foundations on Soils](https://publibrary.sec.usace.army.mil/api/download?filename=EM+1110-1-1905_Geotechincal+Design+of+Shallow+Foundations+on+Soils_2025+07+22+-+Final.pdf&id=54658636-77d2-48df-f26b-5295a01899a7&preview=true)\n- [ASTM D1586：Standard Penetration Test (SPT)](https://www.astm.org/d1586_d1586m.html)\n- [Youd et al. (2001)：NCEER SPT 液化評估修正建議](https://doi.org/10.1061/(ASCE)1090-0241(2001)127:10(817))")
