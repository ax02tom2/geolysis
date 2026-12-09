"""settlement calculation functions."""
from __future__ import annotations
import math
from ._common import _finite, _pct

def consolidation_settlement_1d(*, layer_thickness_m, initial_void_ratio, compression_index,
                                recompression_index, initial_effective_stress_kpa,
                                preconsolidation_stress_kpa, stress_increase_kpa):
    """Primary 1-D consolidation settlement using e-log(sigma') relationship."""
    H=_finite('壓縮層厚度',layer_thickness_m); e0=_finite('初始孔隙比',initial_void_ratio)
    Cc=_finite('壓縮指數 Cc',compression_index); Cr=_finite('回脹／再壓縮指數 Cr',recompression_index)
    s0=_finite('初始有效應力',initial_effective_stress_kpa); sp=_finite('先期固結壓力',preconsolidation_stress_kpa); ds=_finite('應力增量',stress_increase_kpa)
    if H<=0 or e0<=0 or Cc<=0 or Cr<0 or Cr>Cc or s0<=0 or sp<s0 or ds<0:
        raise ValueError('固結參數不合理：H、Cc、σ′0 須為正，0≤Cr≤Cc，σ′p 不可小於 σ′0，Δσ 不可為負')
    sf=s0+ds
    if ds==0: settlement=0.0; regime='無新增應力'
    elif sf<=sp:
        settlement=Cr*H/(1+e0)*math.log10(sf/s0); regime='再壓縮／超固結範圍'
    elif sp>s0:
        settlement=(Cr*H/(1+e0)*math.log10(sp/s0) + Cc*H/(1+e0)*math.log10(sf/sp)); regime='跨越先期固結壓力'
    else:
        settlement=Cc*H/(1+e0)*math.log10(sf/s0); regime='正常固結範圍'
    return {'settlement_m':settlement,'settlement_mm':settlement*1000,'final_effective_stress_kpa':sf,'regime':regime}

def consolidation_allowable_pressure(*, target_settlement_mm, footing_pressure_factor,
                                     layer_thickness_m, initial_void_ratio, compression_index,
                                     recompression_index, initial_effective_stress_kpa,
                                     preconsolidation_stress_kpa, max_pressure_kpa=5000.0, stress_method='2:1'):
    """Find maximum net contact pressure satisfying primary consolidation target.
    footing_pressure_factor is Δσmid/q from the 2:1 rectangular stress method.
    """
    target=_finite('容許固結沉陷',target_settlement_mm); factor=_finite('2:1 應力比',footing_pressure_factor)
    max_pressure=_finite('壓力搜尋上限',max_pressure_kpa)
    if target<=0 or not 0<factor<=1 or max_pressure<=0: raise ValueError('容許沉陷須大於 0、2:1 應力比須在 (0,1]，壓力搜尋上限須大於 0')
    lo,hi=0.0,max_pressure
    for _ in range(80):
        mid=(lo+hi)/2
        r=consolidation_settlement_1d(layer_thickness_m=layer_thickness_m,initial_void_ratio=initial_void_ratio,
            compression_index=compression_index,recompression_index=recompression_index,
            initial_effective_stress_kpa=initial_effective_stress_kpa,
            preconsolidation_stress_kpa=preconsolidation_stress_kpa,stress_increase_kpa=mid*factor)
        if r['settlement_mm']<=target: lo=mid
        else: hi=mid
    final=consolidation_settlement_1d(layer_thickness_m=layer_thickness_m,initial_void_ratio=initial_void_ratio,
        compression_index=compression_index,recompression_index=recompression_index,
        initial_effective_stress_kpa=initial_effective_stress_kpa,
        preconsolidation_stress_kpa=preconsolidation_stress_kpa,stress_increase_kpa=lo*factor)
    at_limit=consolidation_settlement_1d(layer_thickness_m=layer_thickness_m,initial_void_ratio=initial_void_ratio,
        compression_index=compression_index,recompression_index=recompression_index,
        initial_effective_stress_kpa=initial_effective_stress_kpa,
        preconsolidation_stress_kpa=preconsolidation_stress_kpa,stress_increase_kpa=max_pressure*factor)
    return {'qa_primary_consolidation_kpa':lo,'delta_sigma_mid_kpa':lo*factor,
            'search_limit_reached':at_limit['settlement_mm']<=target,**final,
            'method':f'1-D primary consolidation; {stress_method} rectangular stress distribution'}

_USACE_2025_U_TV = (
    (0.0, 0.0), (10.0, 0.008), (20.0, 0.031), (30.0, 0.071),
    (40.0, 0.126), (50.0, 0.197), (60.0, 0.287), (70.0, 0.403),
    (80.0, 0.567), (90.0, 0.848), (93.1, 1.000), (95.0, 1.163),
    (98.0, 1.500), (99.4, 2.000),
)


def _linear_interpolate(x, x0, y0, x1, y1):
    return y0 + (x - x0) * (y1 - y0) / (x1 - x0)


def _terzaghi_time_factor_from_degree(degree_percent):
    """Map U (%) to Tv using USACE 2025 Figure 7-16 tabulated points.

    The figure is tabulated for a linear distribution of excess pore pressure.
    Values above 99.4% use the classical Terzaghi series as a tail approximation;
    U=100% requires infinite time.
    """
    U = _pct('平均固結度 U', degree_percent)
    if U >= 100.0:
        raise ValueError('平均固結度 U 必須小於 100%；理論上 100% 需無限時間')
    if U <= 0.0:
        return 0.0
    for (u0, tv0), (u1, tv1) in zip(_USACE_2025_U_TV, _USACE_2025_U_TV[1:]):
        if U <= u1:
            return _linear_interpolate(U, u0, tv0, u1, tv1)
    # Tail beyond the last tabulated point (99.4%): invert the remaining
    # excess pore-pressure ratio directly. Subtracting the series from 1.0
    # loses precision near complete consolidation, and a fixed Tv upper bound
    # incorrectly truncates valid targets arbitrarily close to 100%.
    target_remaining = (100.0 - U) / 100.0

    def remaining_ratio(tv):
        remaining = 0.0
        for m in range(100):
            odd = 2 * m + 1
            term = (8.0 / (math.pi ** 2 * odd ** 2)
                    * math.exp(-(odd ** 2 * math.pi ** 2 * tv) / 4.0))
            remaining += term
            if term == 0.0:
                break
        return remaining

    lo, hi = 2.0, 4.0
    while remaining_ratio(hi) > target_remaining:
        lo, hi = hi, hi * 2.0
        if not math.isfinite(hi):
            raise ValueError('目標固結度過於接近 100%，超出可表示的時間因子範圍')
    for _ in range(100):
        mid = (lo + hi) / 2.0
        if remaining_ratio(mid) > target_remaining:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _terzaghi_degree_from_time_factor(tv):
    """Map Tv to U (%) using USACE 2025 Figure 7-16 tabulated points."""
    tv = _finite('時間因子 Tv', tv)
    if tv < 0:
        raise ValueError('時間因子 Tv 不可為負')
    if tv == 0:
        return 0.0
    for (u0, tv0), (u1, tv1) in zip(_USACE_2025_U_TV, _USACE_2025_U_TV[1:]):
        if tv <= tv1:
            return _linear_interpolate(tv, tv0, u0, tv1, u1)
    # Beyond Tv=2.0, evaluate the remaining excess pore-pressure ratio
    # directly. Computing U as 1 - (series sum) loses precision through
    # cancellation as U approaches 100%, and an early Tv threshold would
    # discard still-representable residual pressure at finite time.
    remaining = 0.0
    for m in range(100):
        odd = 2 * m + 1
        term = (8.0 / (math.pi ** 2 * odd ** 2)
                * math.exp(-(odd ** 2 * math.pi ** 2 * tv) / 4.0))
        remaining += term
        if term == 0.0:
            break
    degree = (1.0 - remaining) * 100.0
    # At sufficiently large finite Tv, the residual underflows or the final
    # subtraction rounds to 100. Preserve the mathematical asymptote in the
    # returned floating-point value without clipping earlier representable data.
    maximum_finite_degree = math.nextafter(100.0, 0.0)
    return min(maximum_finite_degree, max(0.0, degree))

def consolidation_time_rate(*, primary_settlement_mm, layer_thickness_m,
                            cv_m2_per_day, target_degree_percent=90.0,
                            elapsed_days=None, drainage='double'):
    """Terzaghi 1-D consolidation time rate; Cv in m²/day, Hdr in metres."""
    settlement=_finite('最終主固結沉陷',primary_settlement_mm)
    H=_finite('壓縮層厚度',layer_thickness_m)
    cv=_finite('固結係數 Cv',cv_m2_per_day)
    Utarget=_pct('目標固結度',target_degree_percent)
    if not 0<Utarget<100:
        raise ValueError('目標固結度 U 必須大於 0% 且小於 100%；理論上 100% 需無限時間')
    if settlement<0 or H<=0 or cv<=0:
        raise ValueError('主固結沉陷不可為負；壓縮層厚度與 Cv 須大於 0')
    if drainage=='double': Hdr=H/2.0
    elif drainage=='single': Hdr=H
    else: raise ValueError('排水條件須為 double（雙向）或 single（單向）')
    tv_target=_terzaghi_time_factor_from_degree(Utarget)
    target_days=tv_target*Hdr**2/cv
    result={'target_degree_percent':Utarget,'time_factor_target':tv_target,
            'drainage_path_m':Hdr,'time_to_target_days':target_days,
            'time_to_target_years':target_days/365.25,
            'ultimate_primary_settlement_mm':settlement}
    if elapsed_days is not None:
        elapsed=_finite('經過時間',elapsed_days)
        if elapsed<0: raise ValueError('經過時間不可為負')
        tv_elapsed=elapsed*cv/(Hdr**2)
        Uelapsed=_terzaghi_degree_from_time_factor(tv_elapsed)
        result.update({'elapsed_days':elapsed,'time_factor_elapsed':tv_elapsed,
            'degree_at_elapsed_percent':Uelapsed,
            'primary_settlement_at_elapsed_mm':settlement*Uelapsed/100.0})
    return result


def consolidation_time_rate_layers(*, layer_results, layer_time_parameters,
                                   target_degree_percent=90.0,
                                   elapsed_days=365.25):
    """Integrate independent 1-D Terzaghi time-rate responses for multiple layers.

    Each layer requires its own Cv and drainage path (Drainage='single' or
    'double', or an explicit Hdr_m). C_alpha/e_p are optional; when C_alpha>0,
    e_p is required and t1_days may be supplied. If t1_days is omitted, the
    USACE Figure 7-16 U=99.4% (Tv≈2.0) time is used as an explicitly approximate
    start of secondary compression.
    """
    if not isinstance(layer_results, (list, tuple)) or not layer_results:
        raise ValueError('需提供至少一個已計算主固結沉陷的分層結果')
    if not isinstance(layer_time_parameters, (list, tuple)) or not layer_time_parameters:
        raise ValueError('需逐層提供 Cv 與排水路徑參數')
    Utarget=_pct('目標平均固結度',target_degree_percent)
    if not 0<Utarget<100:
        raise ValueError('目標平均固結度 U 必須大於 0% 且小於 100%')
    elapsed=_finite('共同經過時間',elapsed_days)
    if elapsed<0:
        raise ValueError('共同經過時間不可為負')

    def layer_key(value):
        if value is None:
            return ''
        try:
            number=float(value)
            if not math.isfinite(number):
                return ''
            if number.is_integer():
                return str(int(number))
        except (TypeError, ValueError):
            pass
        return str(value).strip()

    def optional_number(value, name):
        if value is None or str(value).strip()=='':
            return None
        try:
            number=float(value)
        except (TypeError, ValueError):
            raise ValueError(f'{name} 必須為數值或留白')
        if math.isnan(number):
            return None
        return _finite(name, number)

    primary_by_key={}
    for i,row in enumerate(layer_results,1):
        key=layer_key(row.get('Layer',i))
        if not key or key in primary_by_key:
            raise ValueError('主固結分層結果的 Layer 編號不可空白或重複')
        H=_finite('壓縮層厚度',row.get('Thickness_m'))
        S=_finite('最終主固結沉陷',row.get('Settlement_mm'))
        if H<=0 or S<0:
            raise ValueError('各層厚度須大於 0，主固結沉陷不可為負')
        primary_by_key[key]={'Layer':row.get('Layer',i),'Thickness_m':H,
                             'Settlement_mm':S}

    parameter_by_key={}
    for row in layer_time_parameters:
        key=layer_key(row.get('Layer'))
        if not key or key in parameter_by_key:
            raise ValueError('時間參數 CSV 的 Layer 編號不可空白或重複')
        parameter_by_key[key]=row
    if set(parameter_by_key)!=set(primary_by_key):
        missing=sorted(set(primary_by_key)-set(parameter_by_key))
        extra=sorted(set(parameter_by_key)-set(primary_by_key))
        details=[]
        if missing: details.append('缺少 Layer：'+', '.join(missing))
        if extra: details.append('多餘 Layer：'+', '.join(extra))
        raise ValueError('時間參數必須與主固結分層結果一一對應；'+'；'.join(details))

    tv_target=_terzaghi_time_factor_from_degree(Utarget)
    tv_secondary_start=_terzaghi_time_factor_from_degree(99.4)
    prepared=[]
    for key,base in primary_by_key.items():
        params=parameter_by_key[key]
        H=base['Thickness_m']
        cv=_finite('逐層固結係數 Cv',params.get('Cv_m2_per_day'))
        if cv<=0:
            raise ValueError(f'Layer {key} 的 Cv 必須大於 0')
        hdr_input=optional_number(params.get('Hdr_m'),'逐層排水距離 Hdr')
        drainage=str(params.get('Drainage') or '').strip().lower()
        if hdr_input is not None:
            Hdr=hdr_input
            drainage_label='指定 Hdr'
            if Hdr<=0 or Hdr>H:
                raise ValueError(f'Layer {key} 的 Hdr 必須大於 0 且不得超過該層厚度')
        elif drainage=='double':
            Hdr=H/2.0
            drainage_label='double'
        elif drainage=='single':
            Hdr=H
            drainage_label='single'
        else:
            raise ValueError(f'Layer {key} 必須指定 Drainage=single/double，或提供 Hdr_m')
        Ca=optional_number(params.get('C_alpha'),'逐層次壓縮指數 C_alpha')
        Ca=0.0 if Ca is None else Ca
        if Ca<0:
            raise ValueError(f'Layer {key} 的 C_alpha 不可為負')
        ep=optional_number(params.get('e_p'),'主固結完成時孔隙比 e_p')
        t1=optional_number(params.get('t1_days'),'次壓縮起算時間 t1_days')
        t1_source='輸入值'
        if Ca>0:
            if ep is None or ep<0:
                raise ValueError(f'Layer {key} 的 C_alpha>0 時，必須提供 e_p≥0')
            if t1 is None:
                t1=tv_secondary_start*Hdr**2/cv
                t1_source='USACE U=99.4% 近似估算'
            if t1<=0:
                raise ValueError(f'Layer {key} 的 t1_days 必須大於 0')
        else:
            ep=None
            t1=None
            t1_source='未啟用次壓縮'
        prepared.append({
            **base,'Cv_m2_per_day':cv,'Drainage':drainage_label,
            'Hdr_m':Hdr,'C_alpha':Ca,'e_p':ep,'t1_days':t1,
            't1_source':t1_source,
            'time_to_target_days':tv_target*Hdr**2/cv,
        })

    total_primary=sum(row['Settlement_mm'] for row in prepared)
    def average_degree_at(days):
        if total_primary<=0:
            return 0.0
        settled=0.0
        for row in prepared:
            tv=days*row['Cv_m2_per_day']/(row['Hdr_m']**2)
            degree=_terzaghi_degree_from_time_factor(tv)
            settled+=row['Settlement_mm']*degree/100.0
        degree_average=100.0*settled/total_primary
        # Weighted accumulation can round to exactly 100.0 even though each
        # finite-time layer response remains below the mathematical asymptote.
        # Preserve the finite-time invariant for the aggregate result too.
        return min(math.nextafter(100.0,0.0), max(0.0, degree_average))

    if total_primary<=0:
        target_days=0.0
    else:
        low=0.0
        high=max(row['time_to_target_days'] for row in prepared)
        for _ in range(90):
            mid=(low+high)/2.0
            if average_degree_at(mid)<Utarget:
                low=mid
            else:
                high=mid
        target_days=(low+high)/2.0

    layer_output=[]
    total_primary_elapsed=0.0
    total_secondary_elapsed=0.0
    for row in prepared:
        tv_elapsed=elapsed*row['Cv_m2_per_day']/(row['Hdr_m']**2)
        degree=_terzaghi_degree_from_time_factor(tv_elapsed)
        primary_elapsed=row['Settlement_mm']*degree/100.0
        secondary=0.0
        if row['C_alpha']>0 and elapsed>row['t1_days']:
            secondary=(row['C_alpha']*row['Thickness_m']/(1.0+row['e_p'])
                       *math.log10(elapsed/row['t1_days'])*1000.0)
        total_primary_elapsed+=primary_elapsed
        total_secondary_elapsed+=secondary
        layer_output.append({
            **row,'time_factor_at_elapsed':tv_elapsed,
            'degree_at_elapsed_percent':degree,
            'primary_settlement_at_elapsed_mm':primary_elapsed,
            'secondary_settlement_at_elapsed_mm':secondary,
            'total_settlement_at_elapsed_mm':primary_elapsed+secondary,
        })
    average_elapsed=average_degree_at(elapsed)
    return {
        'layer_results':layer_output,
        'target_degree_percent':Utarget,
        'time_to_target_days':target_days,
        'time_to_target_years':target_days/365.25,
        'elapsed_days':elapsed,
        'average_degree_at_elapsed_percent':average_elapsed,
        'ultimate_primary_settlement_mm':total_primary,
        'primary_settlement_at_elapsed_mm':total_primary_elapsed,
        'secondary_settlement_at_elapsed_mm':total_secondary_elapsed,
        'total_settlement_at_elapsed_mm':total_primary_elapsed+total_secondary_elapsed,
        'method':'逐層獨立一維 Terzaghi 固結時間率；USACE EM 1110-1-1905 (2025) §7-18 / Figure 7-16；次壓縮採 Eq. 7-47',
        'limitations':'各層以獨立一維平均固結度模型計算，並在共同經過時間下加總；不是含層間排水阻抗、砂層排水邊界變化、垂直排水井或施工分期的全耦合多層固結分析。每層 Cv 與 Hdr 必須依試驗及實際排水邊界取得。若未輸入 t1_days，次壓縮起算時間以 U=99.4%（Tv≈2.0）近似，正式設計宜以固結試驗判讀 t1 取代。'
    }

def immediate_elastic_settlement(*, net_pressure_kpa, footing_width_m,
                                 soil_modulus_mpa, poisson_ratio=0.5,
                                 influence_factor=0.82):
    """Simplified elastic half-space immediate settlement, q B (1-v²) Ip / Es."""
    q=_finite('即時沉陷淨接觸壓力',net_pressure_kpa)
    B=_finite('基礎短邊',footing_width_m)
    Es=_finite('土壤彈性模數 Es',soil_modulus_mpa)
    nu=_finite('蒲松比',poisson_ratio)
    Ip=_finite('沉陷影響係數 Ip',influence_factor)
    if q<0 or B<=0 or Es<=0 or not -0.99<nu<=0.5 or Ip<=0:
        raise ValueError('q 不可為負；B、Es、Ip 須大於 0；蒲松比須介於 -0.99 至 0.5')
    settlement=q*B*(1.0-nu**2)*Ip/Es
    return {'immediate_settlement_mm':settlement,
            'method':'簡化彈性半空間法：δi = qnet·B·(1−ν²)·Ip/Es',
            'limitations':'均質、線彈性半空間近似；未計入分層、基礎埋深、剛柔性差異與應力依存剛度。Es 應採工作應變範圍代表值；不可與已包含即時變形的經驗法重複加總。'}

def excavation_rebound_recompression(*, layer_thickness_m, initial_void_ratio,
                                     compression_index, recompression_index,
                                     initial_effective_stress_kpa,
                                     preconsolidation_stress_kpa,
                                     excavation_effective_stress_kpa,
                                     final_effective_stress_kpa):
    """Estimate excavation rebound and subsequent recompression using e-log-p indices.

    Idealized NC/OC unloading-reloading path; rebound is negative settlement.
    """
    H=_finite('壓縮層厚度',layer_thickness_m)
    e0=_finite('初始孔隙比',initial_void_ratio)
    Cc=_finite('壓縮指數 Cc',compression_index)
    Cr=_finite('再壓縮指數 Cr',recompression_index)
    s0=_finite('開挖前有效應力',initial_effective_stress_kpa)
    sp=_finite('先期固結壓力',preconsolidation_stress_kpa)
    se=_finite('開挖後有效應力',excavation_effective_stress_kpa)
    sf=_finite('基礎載重後最終有效應力',final_effective_stress_kpa)
    if H<=0 or e0<=0 or Cc<=0 or Cr<0 or Cr>Cc:
        raise ValueError('H、e0、Cc 須大於 0，且 0≤Cr≤Cc')
    if not 0<se<=s0<=sp or sf<se:
        raise ValueError('需符合 0 < σ′exc ≤ σ′0 ≤ σ′p，且 σ′f ≥ σ′exc')
    denom=1.0+e0
    rebound=-Cr*H/denom*math.log10(s0/se)
    e_exc=e0+Cr*math.log10(s0/se)
    if sf<=sp:
        delta_e=Cr*math.log10(sf/se)
        regime='最終應力仍在先期固結壓力以下（再壓縮）'
    else:
        delta_e=(Cr*math.log10(sp/se)+Cc*math.log10(sf/sp))
        regime='最終應力超過先期固結壓力（再壓縮＋主壓縮）'
    # USACE Eq. 7-40 uses the void ratio at the post-excavation stress.
    recompression=H*delta_e/(1.0+e_exc)
    net=rebound+recompression
    return {'rebound_mm':rebound*1000.0,
            'recompression_settlement_mm':recompression*1000.0,
            'net_settlement_mm':net*1000.0,
            'regime':regime,
            'method':'USACE EM 1110-1-1905 (2025) §7-15 / Table 7-10; idealized e-log-p path',
            'limitations':'以 Cr/Cc 理想化 e-log-p 曲線估算；實際開挖回彈量可能小於理論值，需以卸載－再載重固結試驗曲線校核。'}

def combine_settlement_stage_movements(*, immediate_settlement_mm=0.0,
                                         primary_settlement_mm=0.0,
                                         secondary_settlement_mm=0.0,
                                         excavation_rebound_mm=0.0,
                                         post_excavation_recompression_mm=0.0):
    """Combine non-overlapping vertical movements across construction stages.

    Downward settlement is positive and excavation rebound/heave is negative.
    The ordinary primary-settlement path and the post-excavation recompression
    path are mutually exclusive: the latter already represents the loading
    compression after excavation and must not be added to a separate primary
    consolidation result from the pre-excavation state.
    """
    immediate = _finite("即時／彈性沉陷", immediate_settlement_mm)
    primary = _finite("主固結沉陷", primary_settlement_mm)
    secondary = _finite("次壓縮沉陷", secondary_settlement_mm)
    rebound = _finite("開挖回彈位移", excavation_rebound_mm)
    recompression = _finite("開挖後再壓縮沉陷", post_excavation_recompression_mm)
    if immediate < 0 or primary < 0 or secondary < 0 or recompression < 0:
        raise ValueError("即時、主固結、次壓縮及開挖後再壓縮沉陷不可為負")
    if rebound > 0:
        raise ValueError("開挖回彈須以負值表示隆起；向下位移為正")
    if primary > 0 and recompression > 0:
        raise ValueError(
            "主固結與開挖後再壓縮為互斥計算路徑；再壓縮已包含開挖後載重壓縮，"
            "不可再加上由開挖前狀態計算的主固結沉陷"
        )
    total = immediate + primary + secondary + rebound + recompression
    components = {
        "immediate_settlement_mm": immediate,
        "primary_settlement_mm": primary,
        "secondary_settlement_mm": secondary,
        "excavation_rebound_mm": rebound,
        "post_excavation_recompression_mm": recompression,
    }
    return {
        **components,
        "total_settlement_mm": total,
        "movement_convention": "向下沉陷為正；開挖回彈／隆起為負",
        "method": "施工階段非重複位移分量代數加總",
    }


def differential_settlement(*, settlement_a_mm, settlement_b_mm, spacing_m):
    """Compute differential settlement/angular distortion from signed vertical movements.

    Positive movement is downward settlement; negative movement is rebound or heave.
    """
    a=_finite('位置 A 總沉陷',settlement_a_mm)
    b=_finite('位置 B 總沉陷',settlement_b_mm)
    spacing=_finite('兩位置水平距離',spacing_m)
    if spacing<=0:
        raise ValueError('兩位置水平距離須大於 0')
    # Signed vertical movements are accepted: positive is downward settlement,
    # negative is rebound/heave. Differential movement is the absolute difference.
    delta=abs(a-b)
    return {'settlement_a_mm':a,'settlement_b_mm':b,
            'differential_settlement_mm':delta,
            'spacing_m':spacing,'angular_distortion':(delta/1000.0)/spacing,
            'angular_distortion_ratio':(delta/1000.0)/spacing,
            'method':'兩點帶正負號的垂直位移差／水平距離（向下為正、回彈／隆起為負）；未自動套用建築物容許值'}

def estimate_void_ratio_at_primary_end(*, initial_void_ratio,
                                         layer_thickness_m,
                                         primary_settlement_mm):
    """Estimate end-of-primary void ratio from 1-D vertical compression.

    Uses settlement = H * (e0 - ep) / (1 + e0). A laboratory e value at
    t100 remains preferable when available.
    """
    e0=_finite('初始孔隙比 e0',initial_void_ratio)
    H=_finite('壓縮層厚度',layer_thickness_m)
    settlement=_finite('主固結沉陷',primary_settlement_mm)
    if e0<0 or H<=0 or settlement<0:
        raise ValueError('初始孔隙比與主固結沉陷不可為負，壓縮層厚度須大於 0')
    ep=e0-(settlement/(1000.0*H))*(1.0+e0)
    if ep<0:
        raise ValueError('由主固結沉陷反算的 ep 小於 0；請檢查厚度／沉陷資料或使用固結試驗 t100 孔隙比')
    return ep


def secondary_compression_settlement(*, layer_thickness_m,
                                      secondary_compression_index,
                                      void_ratio_at_primary_end,
                                      time_start_days, time_end_days):
    """Secondary compression after primary consolidation, USACE Eq. 7-47."""
    H=_finite('次壓縮層厚度',layer_thickness_m)
    Ca=_finite('次壓縮指數 Cα',secondary_compression_index)
    ep=_finite('主固結完成時孔隙比 ep',void_ratio_at_primary_end)
    t1=_finite('次壓縮起算時間 t1',time_start_days)
    t2=_finite('計算終止時間 t2',time_end_days)
    if H<=0 or Ca<0 or ep<0 or t1<=0 or t2<=t1:
        raise ValueError('H 須大於 0、Cα 不可為負、ep 不可為負值，且 t2 必須大於 t1>0')
    settlement=Ca*H/(1.0+ep)*math.log10(t2/t1)
    return {'secondary_settlement_m':settlement,
            'secondary_settlement_mm':settlement*1000.0,
            'time_ratio':t2/t1,
            'method':'USACE EM 1110-1-1905 (2025) Eq. 7-47'}

def usace_settlement_design_pressure(*, gross_equivalent_pressure_kpa,
        ultimate_bearing_kpa, factor_of_safety=3.0):
    """Apply the USACE 2025 settlement pressure limit.

    Settlement calculations use the applicable gross pressure (q) or gross
    equivalent pressure (q_eq), limited to q_ult / FS. For eccentric footings,
    the caller must supply q_eq rather than average V/A.
    """
    q=_finite('gross／gross equivalent pressure q or qeq',gross_equivalent_pressure_kpa)
    qult=_finite('gross ultimate bearing pressure qult',ultimate_bearing_kpa)
    fs=_finite('承載力安全係數 FS',factor_of_safety)
    if q<=0 or qult<=0 or fs<=1:
        raise ValueError('q／qeq 與 qult 須大於 0，承載力安全係數 FS 須大於 1')
    limit=qult/fs
    used=min(q,limit)
    return {
        'input_gross_equivalent_pressure_kpa':q,
        'ultimate_bearing_pressure_kpa':qult,
        'factor_of_safety':fs,
        'capacity_pressure_limit_kpa':limit,
        'design_pressure_kpa':used,
        'capacity_limit_governs':limit<q,
        'minimum_usace_static_bearing_fs':3.0,
        'meets_usace_static_bearing_fs':fs>=3.0,
        'method':'USACE EM 1110-1-1905 (2025), §7-2 and settlement method procedures',
        'limitations':'輸入 q 應為適用的 gross bearing pressure；偏心基礎應輸入 qeq。沉陷計算採 min(q 或 qeq, qult/FS)。本函式只執行壓力上限控制，不代替模組五的實際承載力、偏心、滑動、抗浮及整體穩定檢核。'
    }


def _burland_influence_depth_m(*, width_m, granular_layer_thickness_m,
                                  n_decreases_with_depth=False,
                                  loose_layer_thickness_m=None):
    B = _finite('基礎寬度 B', width_m)
    Hs = _finite('砂／礫層厚度 Hs', granular_layer_thickness_m)
    if B <= 0 or Hs <= 0:
        raise ValueError('基礎寬度 B 與砂／礫層厚度 Hs 必須大於 0')
    if n_decreases_with_depth:
        if loose_layer_thickness_m is None:
            raise ValueError('N60 隨深度下降時，須另輸入鬆弱層底深度；不可用砂／礫層總厚度 Hs 代替')
        Hloose = _finite('鬆弱層底深度', loose_layer_thickness_m)
        if Hloose <= 0 or Hloose > Hs:
            raise ValueError('鬆弱層底深度須大於 0，且不得超過砂／礫層總厚度 Hs')
        return min(2.0 * B, Hloose)
    Bft = B / 0.3048
    return 1.43 * Bft ** 0.7 * 0.3048


def burland_burbidge_2025_settlement(*, n60_average, width_m, length_m,
                                      gross_pressure_kpa, initial_effective_stress_kpa,
                                      preconsolidation_stress_kpa, granular_layer_thickness_m,
                                      years=30.0, load_type='static',
                                      overconsolidated=False, gravel_adjustment=False,
                                      fine_sand_saturated=False, n_decreases_with_depth=False,
                                      loose_layer_thickness_m=None):
    """USACE EM 1110-1-1905 (31 Jul 2025), §7-13 Burland-Burbidge SPT method.

    Uses N60 (not (N1)60) averaged over the influence zone. Imperial equations
    are evaluated in ft/tsf and converted to mm/kPa. This is a granular-soil
    settlement estimate, not a bearing-capacity check.
    """
    N=_finite('影響深度內平均 N60',n60_average)
    B=_finite('基礎寬度 B',width_m); L=_finite('基礎長度 L',length_m)
    q=_finite('總接觸壓力 q',gross_pressure_kpa)
    s0=_finite('影響深度內平均初始有效應力',initial_effective_stress_kpa)
    sp=_finite('先期固結壓力',preconsolidation_stress_kpa)
    Hs=_finite('基礎底下砂礫層厚度',granular_layer_thickness_m)
    t=_finite('載重作用時間',years)
    if N<=0 or B<=0 or L<B or q<=0 or s0<0 or (overconsolidated and (sp<=0 or sp<s0)) or Hs<=0 or t<=0:
        raise ValueError('B、N60、q、層厚及時間須為正；L≥B；有效應力不可為負')
    if t < 3.0:
        raise ValueError(
            'Burland–Burbidge (1985) 的時間修正僅提供載重後 t≥3 年的 C3 式；'
            '不足 3 年時不可外插式 7-34。請改用具有短期適用依據的沉陷方法。'
        )
    if gravel_adjustment and fine_sand_saturated:
        raise ValueError('礫土修正與飽和細砂／粉土膨脹修正不可同時套用，請依土壤粒徑組成選擇')
    if gravel_adjustment: N*=1.25
    if fine_sand_saturated and N>15: N=15+0.5*(N-15)
    Bft=B/0.3048; Lft=L/0.3048; Hsft=Hs/0.3048
    zi_m=_burland_influence_depth_m(
        width_m=B,granular_layer_thickness_m=Hs,
        n_decreases_with_depth=n_decreases_with_depth,
        loose_layer_thickness_m=loose_layer_thickness_m)
    zi_ft=zi_m/0.3048
    if zi_ft<=0: raise ValueError('影響深度計算結果不合理')
    ic_tsf_inv=0.35/(N**1.4)
    c1=max(1.0,(1.25*(Lft/Bft)/(Lft/Bft+0.25))**2)
    ratio=Hsft/zi_ft
    c2=min(1.0,ratio*(2.0-ratio)) if ratio<1.0 else 1.0
    if load_type=='static': r3,rt=0.3,0.2
    elif load_type=='fluctuating': r3,rt=0.7,0.8
    else: raise ValueError('載重型態須為 static 或 fluctuating')
    # Burland & Burbidge (1985) define this logarithmic time correction for
    # t >= 3 years. The first-three-year increment R3 is not a supported
    # short-term interpolation rule; reject t < 3 instead of extrapolating it.
    # USACE EM 1110-1-1905 (2025), Eq. 7-34 retains the same C3 expression.
    c3=1.0+r3+rt*math.log10(t/3.0)
    # Convert stresses to tsf; USACE equations 7-29 to 7-31 return ft.
    q_tsf=q/95.7605; s0_tsf=s0/95.7605; sp_tsf=(sp if overconsolidated else s0)/95.7605
    total=q_tsf+s0_tsf
    if not overconsolidated:
        settlement_ft=c1*c2*c3*(q_tsf+sp_tsf)*zi_ft*ic_tsf_inv
        regime='正常固結顆粒土'
    elif total<=sp_tsf:
        settlement_ft=c1*c2*c3*(q_tsf+s0_tsf)*zi_ft*ic_tsf_inv/3.0
        regime='超固結且未超過先期固結壓力'
    else:
        settlement_ft=c1*c2*c3*(total-(2.0/3.0)*sp_tsf)*zi_ft*ic_tsf_inv
        regime='超固結且超過先期固結壓力'
    return {'settlement_mm':settlement_ft*304.8,'influence_depth_m':zi_ft*0.3048,
            'Ic_tsf_inv':ic_tsf_inv,'N60_average_used':N,'C1_shape':c1,
            'C2_layer':c2,'C3_time':c3,'regime':regime,
            'method':'USACE EM 1110-1-1905 (2025) §7-13 / Burland & Burbidge SPT',
            'limitations':'僅適用砂土／礫土；平均 N60 必須取基礎底至影響深度內，不能用 (N1)60 或以單一點 N 值取代剖面平均。影響深度公式假設 N60 隨深度不減；若 N60 下降，依規範採 2B 或至鬆弱層底（取較小者）。本法仍為經驗沉陷估算，須另做極限承載力與差異沉陷檢核。'}

def burland_burbidge_2025_allowable_pressure(*, target_settlement_mm, max_pressure_kpa=5000.0, **kwargs):
    """Invert the 2025 Burland-Burbidge settlement equation for gross pressure."""
    target=_finite('容許沉陷量',target_settlement_mm)
    upper=_finite('壓力搜尋上限',max_pressure_kpa)
    if target<=0 or upper<=0: raise ValueError('容許沉陷量及壓力搜尋上限須大於 0')
    lo,hi=0.0,upper
    for _ in range(90):
        mid=(lo+hi)/2.0
        r=burland_burbidge_2025_settlement(gross_pressure_kpa=max(mid,1e-12),**kwargs)
        if r['settlement_mm']<=target: lo=mid
        else: hi=mid
    at_zero=burland_burbidge_2025_settlement(gross_pressure_kpa=1e-12,**kwargs)
    at_limit=burland_burbidge_2025_settlement(gross_pressure_kpa=upper,**kwargs)
    result=burland_burbidge_2025_settlement(gross_pressure_kpa=max(lo,1e-12),**kwargs)
    result.update({'qa_settlement_gross_kpa':lo,
                   'pressure_search_limit_reached':at_limit['settlement_mm']<=target,
                   'no_feasible_pressure':at_zero['settlement_mm']>target,
                   'target_settlement_mm':target})
    return result

def burland_burbidge_average_n60_from_profile(profile, *, width_m, granular_layer_thickness_m,
                                                n_decreases_with_depth=False,
                                                loose_layer_thickness_m=None,
                                                gravel_adjustment=False,
                                                fine_sand_saturated=False):
    """Compute arithmetic mean adjusted N60 within the 2025 USACE influence zone.

    Optional row-wise Burland_Material values are:
      standard, fine_sand_silt_saturated, gravel_sandy_gravel.
    If any row is tagged, every selected row must be tagged and global
    material switches must be off. Otherwise the legacy global switches apply.
    """
    B=_finite('基礎寬度 B',width_m); Hs=_finite('砂／礫層厚度',granular_layer_thickness_m)
    if B<=0 or Hs<=0 or not profile: raise ValueError('需提供正值 B、層厚及至少一筆 N60 剖面資料')
    if gravel_adjustment and fine_sand_saturated:
        raise ValueError('礫土修正與飽和細砂／粉土膨脹修正不可同時套用，請依土壤粒徑組成選擇')
    def has_material_value(value):
        if value is None or not str(value).strip():
            return False
        try:
            if math.isnan(float(value)):
                return False
        except (TypeError, ValueError):
            pass
        return True
    row_material_mode=any(has_material_value(row.get('Burland_Material')) for row in profile)
    if row_material_mode and (gravel_adjustment or fine_sand_saturated):
        raise ValueError('已提供逐點 Burland_Material；請關閉全剖面礫土／細砂修正，避免重複套用')
    zi=_burland_influence_depth_m(
        width_m=B,granular_layer_thickness_m=Hs,
        n_decreases_with_depth=n_decreases_with_depth,
        loose_layer_thickness_m=loose_layer_thickness_m)
    selected=[]
    selected_adjustments=[]
    seen_depths=[]
    valid_profile_depths=[]
    for row in profile:
        if 'Depth_below_base_m' not in row or 'N60' not in row:
            raise ValueError('SPT 剖面 CSV 必須包含 Depth_below_base_m、N60 欄位')
        z=_finite('Depth_below_base_m',row['Depth_below_base_m'])
        n=_finite('N60',row['N60'])
        if z<0 or n<=0: raise ValueError('SPT 剖面深度不可為負，N60 必須大於 0')
        if any(abs(z - prior) <= 0.001 for prior in seen_depths):
            raise ValueError(f'SPT 剖面深度 {z:g} m 與既有測點相距不超過 1 mm，視為重複深度')
        seen_depths.append(z)
        valid_profile_depths.append(z)
        if z<=zi:
            raw_n=n
            if row_material_mode:
                material=row.get('Burland_Material')
                if not has_material_value(material):
                    raise ValueError(f'深度 {z:g} m 位於影響深度 Zi 內，但未填 Burland_Material；請逐點指定 standard、fine_sand_silt_saturated 或 gravel_sandy_gravel')
                material=str(material).strip().lower()
                if material not in ('standard','fine_sand_silt_saturated','gravel_sandy_gravel'):
                    raise ValueError(f'深度 {z:g} m 的 Burland_Material 值無效；僅接受 standard、fine_sand_silt_saturated 或 gravel_sandy_gravel')
                if material=='fine_sand_silt_saturated':
                    if n>15: n=15+0.5*(n-15)
                    adjustment='飽和細砂／粉土；N60>15 時依式 4-7 修正'
                elif material=='gravel_sandy_gravel':
                    n*=1.25
                    adjustment='礫土／砂礫土；N60×1.25'
                else:
                    adjustment='一般土層；未另作粒料修正'
            else:
                if fine_sand_saturated and n>15:
                    n=15+0.5*(n-15)
                if gravel_adjustment:
                    n*=1.25
                adjustment=('飽和細砂／粉土；逐點 N60>15 依式 4-7 修正' if fine_sand_saturated else
                            '礫土／砂礫土；逐點 N60×1.25' if gravel_adjustment else '未另作粒料修正')
            selected.append((z,raw_n,n))
            selected_adjustments.append(adjustment)
    if not selected: raise ValueError(f'影響深度 Zi={zi:.2f} m 內沒有 SPT 測點')
    ordered=sorted(zip(selected,selected_adjustments),key=lambda item:item[0][0])
    selected=[item[0] for item in ordered]
    selected_adjustments=[item[1] for item in ordered]
    adjustment_notes=[]
    if row_material_mode:
        used=sorted({x for x in selected_adjustments if x!='一般土層；未另作粒料修正'})
        if used: adjustment_notes.extend(used)
        adjustment_notes.append('逐點依 Burland_Material 分類修正')
    else:
        if fine_sand_saturated:
            adjustment_notes.append('飽和極細砂／粉土：逐點 N60>15 依 USACE 式 4-7 修正')
        if gravel_adjustment:
            adjustment_notes.append('礫土／砂礫土：逐點 N60×1.25')
    quality_warnings=[]
    profile_bottom=max(valid_profile_depths)
    if len(selected)==1:
        quality_warnings.append('影響深度內僅有 1 個有效 SPT 測點；算術平均代表性有限，應補充資料或採保守判斷。')
    if profile_bottom<zi-1e-9:
        quality_warnings.append(f'有效 SPT 剖面最深僅 {profile_bottom:.2f} m，未達影響深度 Zi={zi:.2f} m；本結果屬資料深度不足的暫估。')
    return {'N60_average':sum(adjusted for _,_,adjusted in selected)/len(selected),
            'influence_depth_m':zi,'selected_count':len(selected),
            'selected_profile':selected,'selected_adjustments':selected_adjustments,
            'profile_bottom_m':profile_bottom,'data_quality_warnings':quality_warnings,
            'adjustments':'；'.join(adjustment_notes)+'；逐點修正後算術平均' if adjustment_notes else '未另作粒料修正'}

def burland_burbidge_average_n60_from_ground_profile(profile, *, foundation_depth_m,
        width_m, granular_layer_thickness_m, n_decreases_with_depth=False,
        loose_layer_thickness_m=None, gravel_adjustment=False, fine_sand_saturated=False):
    """Convert a Module 3 ground-referenced SPT N60 profile to footing-base depths.

    Refusal / partial-penetration rows with no N60 are excluded. Values above
    the footing base are excluded after converting z = Depth_m - Df.
    """
    Df=_finite('基礎埋深 Df',foundation_depth_m)
    if Df<0:
        raise ValueError('基礎埋深不可為負')
    if not profile:
        raise ValueError('模組三尚無有效 SPT 剖面資料')
    converted=[]
    for row in profile:
        if 'Depth_m' not in row or 'N60' not in row:
            raise ValueError('模組三 SPT 剖面必須包含 Depth_m、N60 欄位')
        depth=_finite('SPT 地表下深度',row['Depth_m'])
        if depth<0:
            raise ValueError('SPT 地表下深度不可為負')
        z=depth-Df
        if z < -1e-9:
            continue
        raw_n=row['N60']
        if raw_n is None or (isinstance(raw_n,(int,float)) and math.isnan(float(raw_n))):
            continue
        n=_finite('N60',raw_n)
        converted.append({'Depth_below_base_m':max(0.0,z),'N60':n, **({'Burland_Material':row.get('Burland_Material')} if 'Burland_Material' in row else {})})
    if not converted:
        raise ValueError('基礎底以下沒有可用的 N60 測點；拒錘／部分貫入列不納入平均')
    result=burland_burbidge_average_n60_from_profile(
        converted,width_m=width_m,granular_layer_thickness_m=granular_layer_thickness_m,
        n_decreases_with_depth=n_decreases_with_depth,
        loose_layer_thickness_m=loose_layer_thickness_m,
        gravel_adjustment=gravel_adjustment,fine_sand_saturated=fine_sand_saturated)
    result['foundation_depth_m']=Df
    result['source_depth_reference']='Depth_m measured from ground surface; converted to depth below footing base'
    return result




def menard_rousseau_pmt_settlement_2025(*, pmt_moduli, footing_width_m,
                                         footing_length_m, gross_pressure_kpa,
                                         base_effective_stress_kpa,
                                         equivalent_net_limit_pressure_kpa,
                                         yield_pressure_kpa,
                                         soil_type="sand", consolidation_state="normally_consolidated",
                                          rock_condition=None,
                                         lambda_d=None, lambda_c=None, round_footing=False,
                                         ultimate_bearing_kpa=None, factor_of_safety=3.0,
                                         deep_uniform_deposit_confirmed=False, soft_layers=None,
                                         soft_layer_profile_reviewed=False):
    """USACE 2025 Ménard-Rousseau PMT settlement for deep uniform deposits (Eq. 7-11).

    pmt_moduli is a list of {group: E1|E2|E345|E678|E916, E0_kpa}.
    The five groups follow Figure 7-12/Table 7-5; each group uses a harmonic mean.
    """
    B = _finite("基礎寬度 B", footing_width_m)
    L = _finite("基礎長度 L", footing_length_m)
    q = _finite("基礎底 gross q／qeq", gross_pressure_kpa)
    sigD = _finite("基礎底初始有效應力", base_effective_stress_kpa)
    pne = _finite("PMT 等效淨極限壓力 pne", equivalent_net_limit_pressure_kpa)
    py = _finite("PMT 屈服壓力 Py", yield_pressure_kpa)
    fs = _finite("承載力安全係數", factor_of_safety)
    if B <= 0 or L < B or q <= 0 or sigD < 0 or pne <= 0 or py <= 0 or fs <= 1.0 or not pmt_moduli:
        raise ValueError("基礎尺寸、壓力或 PMT 模數資料不合理；承載力安全係數 FS 必須大於 1.0")
    if soft_layers:
        if not soft_layer_profile_reviewed:
            raise ValueError("使用式 7-12 前，必須確認已辨識至少 2B／6B，並延伸至 Δσz < 0.1q 的所有軟弱／鬆散層")
    elif not deep_uniform_deposit_confirmed:
        raise ValueError("式 7-11 僅適用深層且相對均質土層；若 2B／6B 內有軟弱層或鬆散夾層，須輸入軟弱層資料改用式 7-12")
    if soil_type not in ("clay", "silt", "sand", "sand_gravel", "peat", "rock"):
        raise ValueError("PMT 土類須為 clay、silt、sand、sand_gravel、peat 或 rock")
    if soil_type == "rock":
        if rock_condition not in ("extremely_fractured", "other", "slightly_fractured_or_extremely_weathered"):
            raise ValueError("USACE Table 7-6 岩石 PMT 須選 extremely_fractured、other 或 slightly_fractured_or_extremely_weathered")
    elif rock_condition is not None:
        raise ValueError("rock_condition 僅適用 soil_type='rock'")
    if consolidation_state not in ("auto", "overconsolidated", "normally_consolidated", "weathered_remolded"):
        raise ValueError("未知 PMT 土層狀態")
    if round_footing:
        if abs(L - B) > 1e-6:
            raise ValueError("圓形基礎請以等效直徑輸入，需令 L = B")
        ld = lc = 1.0
    else:
        if lambda_d is None or lambda_c is None:
            raise ValueError("非圓形基礎須依 USACE Figure 7-11 輸入 λd 與 λc；本工具不以未經數位化的圖表猜值")
        ld = _finite("λd", lambda_d)
        lc = _finite("λc", lambda_c)
        # USACE 2025 Figure 7-11 chart bounds: λd is plotted on 1.0–2.5;
        # λc curve remains approximately 1.0–1.5. The λd curve is above λc.
        if not 1.0 <= ld <= 2.5 or not 1.0 <= lc <= 1.5:
            raise ValueError("USACE Figure 7-11 範圍：λd 須介於 1.0–2.5，λc 須介於 1.0–1.5；不可外插")
        if ld < lc:
            raise ValueError("USACE Figure 7-11 中 λd 曲線高於 λc；請核對兩個讀值與 L/B")

    # USACE Table 7-5 Step 1 checks the actual gross (or gross-equivalent)
    # pressure applied in the geotechnical problem against Py.  The later
    # qult/FS cap in Step 4 is only the pressure used in the settlement
    # equation; it must not conceal an applied load that exceeds Py.
    if q > py:
        raise ValueError(f"實際輸入 gross q／qeq={q:.1f} kPa 超過 PMT 屈服壓力 Py={py:.1f} kPa；須改用對應實際壓力的割線模數")
    if ultimate_bearing_kpa is not None:
        qult = _finite("極限承載力 qult", ultimate_bearing_kpa)
        if qult <= 0:
            raise ValueError("輸入 qult 時必須大於 0")
        q_used = min(q, qult / fs)
    else:
        q_used = q
    q_net = q_used - sigD
    if q_net <= 0:
        raise ValueError("gross q／qeq 不大於基礎底初始有效應力，無正的新增壓力")
    groups = {"E1": [], "E2": [], "E345": [], "E678": [], "E916": []}
    for row in pmt_moduli:
        group = str(row.get("group", "")).strip().upper()
        if group not in groups:
            raise ValueError("PMT group 僅接受 E1、E2、E345、E678、E916")
        E0 = _finite("PMT E0", row.get("E0_kpa"))
        if E0 <= 0:
            raise ValueError("PMT E0 必須大於 0")
        groups[group].append(E0)
    missing = [name for name, values in groups.items() if not values]
    if missing:
        raise ValueError("PMT 剖面缺少 Figure 7-12 分組：" + ", ".join(missing))
    harmonic = {name: len(values) / sum(1.0 / value for value in values)
                for name, values in groups.items()}
    E1, E2, E345, E678, E916 = (harmonic[x] for x in ("E1", "E2", "E345", "E678", "E916"))
    inv_Ed = 0.25 * (
        1.0 / E1 + 1.0 / (0.85 * E2) + 1.0 / E345
        + 1.0 / (2.5 * E678) + 1.0 / (2.5 * E916)
    )
    Ed = 1.0 / inv_Ed
    Ec = E1

    def _alpha(E, ratio):
        if soil_type == "rock":
            return {
                "extremely_fractured": 1.0/3.0,
                "other": 0.5,
                "slightly_fractured_or_extremely_weathered": 2.0/3.0,
            }[rock_condition]
        if consolidation_state == "auto":
            if soil_type == "peat":
                raise ValueError("USACE Table 7-6 僅列正常固結泥炭 α=1；請先確認泥炭為正常固結後選擇 normally_consolidated，不可由 E/pne 自動推定")
            if soil_type == "clay":
                if ratio > 16.0: return 1.0
                if 7.0 <= ratio <= 9.0:
                    raise ValueError(
                        "USACE Table 7-6：clay 的 E/pne=7–9 列於 weathered/remolded 狀態，"
                        "且 E/pne=9 同時位於 normally consolidated 的 9–16 邊界；"
                        "E/pne 本身不能證明土層狀態，請先確認並明確選擇 "
                        "normally_consolidated 或 weathered_remolded，不可由 auto 推定 α"
                    )
                if 9.0 < ratio <= 16.0: return 2.0/3.0
            elif soil_type == "silt":
                if ratio > 14.0: return 2.0/3.0
                if 8.0 <= ratio <= 14.0: return 0.5
            elif soil_type == "sand":
                if ratio > 12.0: return 0.5
                if 7.0 <= ratio <= 12.0: return 1.0/3.0
            elif soil_type == "sand_gravel":
                if ratio > 10.0: return 1.0/3.0
                if 6.0 <= ratio <= 10.0: return 0.25
            raise ValueError(f"USACE Table 7-6：{soil_type} 的 E/pne={ratio:.2f} 不在列示範圍；不外插 α")
        if soil_type == "peat":
            if consolidation_state != "normally_consolidated":
                raise ValueError("USACE Table 7-6 僅列 NC peat 的 α=1；其他 peat 狀態不外插")
            return 1.0
        if consolidation_state == "weathered_remolded":
            if soil_type == "clay":
                if not 7.0 <= ratio <= 9.0:
                    raise ValueError(f"USACE Table 7-6：weathered/remolded clay 的 E/pne 適用範圍 7–9，目前 {ratio:.2f}；不外插 α")
                return 0.5
            return {"silt": 0.5, "sand": 1.0/3.0, "sand_gravel": 0.25}[soil_type]
        threshold = {
            "clay": (16.0, 9.0, 16.0, 2.0/3.0, 1.0),
            "silt": (14.0, 8.0, 14.0, 0.5, 2.0/3.0),
            "sand": (12.0, 7.0, 12.0, 1.0/3.0, 0.5),
            "sand_gravel": (10.0, 6.0, 10.0, 0.25, 1.0/3.0),
        }[soil_type]
        oc_limit, nc_low, nc_high, alpha_nc, alpha_oc = threshold
        if consolidation_state == "overconsolidated":
            if ratio <= oc_limit:
                raise ValueError(f"USACE Table 7-6：{soil_type} OC 要求 E/pne > {oc_limit:g}，目前 {ratio:.2f}；不外插 α")
            return alpha_oc
        if not nc_low <= ratio <= nc_high:
            raise ValueError(f"USACE Table 7-6：{soil_type} NC 的 E/pne 適用範圍 {nc_low:g}–{nc_high:g}，目前 {ratio:.2f}；不外插 α")
        return alpha_nc

    alpha_d = _alpha(Ed, Ed / pne)
    alpha_c = _alpha(Ec, Ec / pne)
    B0 = 0.6096
    deviatoric_m = (2.0 / (9.0 * Ed)) * q_net * B0 * (ld * B / B0) ** alpha_d
    spherical_m = (alpha_c / (9.0 * Ec)) * q_net * lc * B
    soft_details = []
    soft_total_m = 0.0
    if soft_layers:
        minimum_soft_depth = (6.0 if L / B > 10.0 else 2.0) * B
        soft_intervals = []
        for index, row in enumerate(soft_layers, 1):
            H = _finite("軟弱層厚度", row.get("thickness_m"))
            z = _finite("軟弱層中心深度", row.get("depth_center_m"))
            EL = _finite("軟弱層 PMT 模數 EL", row.get("E_L_kpa"))
            pneL = _finite("軟弱層等效淨極限壓力 pne", row.get("pne_kpa"))
            if H <= 0 or z < H / 2.0 or EL <= 0 or pneL <= 0:
                raise ValueError(f"PMT 軟弱層第 {index} 筆厚度、深度、EL、pne 不合理；深度需完全位於基礎底以下")
            interval = (z - H / 2.0, z + H / 2.0)
            if any(interval[0] < previous[1] - 1e-9 and interval[1] > previous[0] + 1e-9 for previous in soft_intervals):
                raise ValueError(f"PMT 軟弱層第 {index} 筆與其他輸入層重疊；同一土層不可重複計算")
            soft_intervals.append(interval)
            if EL >= Ed:
                raise ValueError(f"PMT 軟弱層第 {index} 筆 EL 必須小於深層等效 Ed")
            alpha_L = _alpha(EL, EL / pneL)
            raw_iz = row.get("I_sigma")
            if raw_iz is not None and not (isinstance(raw_iz, float) and math.isnan(raw_iz)):
                Iz = _finite("軟弱層應力影響係數 I_sigma", raw_iz)
            elif L / B > 10.0:
                a = B / 2.0
                Iz = (2.0 / math.pi) * (math.atan(a / z) + a * z / (a*a + z*z))
            else:
                Iz = boussinesq_rectangular_center_factor(B, L, z)
            if not 0.0 <= Iz <= 1.0:
                raise ValueError(f"PMT 軟弱層第 {index} 筆 I_sigma 必須介於 0 與 1")
            # USACE EM 1110-1-1905 (2025), §§6-5(c), 7-11:
            # include the minimum 2B/6B depth, and continue deeper while the
            # induced vertical stress remains significant (Delta-sigma_z >=
            # 0.1 times the applied net pressure). I_sigma is Delta-sigma_z/q_net.
            layer_bottom = interval[1]
            if interval[0] >= minimum_soft_depth - 1e-9 and Iz < 0.1 - 1e-9:
                raise ValueError(
                    f"PMT 軟弱層第 {index} 筆位於最低檢核深度 "
                    f"{minimum_soft_depth:.2f} m 以下，且 I_sigma={Iz:.3f}<0.10；"
                    "依 USACE 2025 應力影響準則，該處 Δσz 已低於 0.1q，可不再納入式 7-12"
                )
            component_m = alpha_L * (1.0 / EL - 1.0 / Ed) * Iz * q_net * H
            if component_m < 0:
                raise ValueError("PMT 軟弱層計算出負沉陷增量，請檢查 EL、Ed 及試驗資料")
            soft_total_m += component_m
            soft_details.append({"Layer": row.get("Layer", index), "Depth_center_m": z,
                "Thickness_m": H, "E_L_kPa": EL, "pne_kPa": pneL,
                "alpha_L": alpha_L, "I_sigma": Iz, "Settlement_mm": component_m * 1000.0})
    total_m = deviatoric_m + spherical_m + soft_total_m
    return {
        "settlement_mm": total_m * 1000.0,
        "deviatoric_settlement_mm": deviatoric_m * 1000.0,
        "spherical_settlement_mm": spherical_m * 1000.0,
        "soft_layer_settlement_mm": soft_total_m * 1000.0,
        "soft_layer_results": soft_details,
        "gross_pressure_used_kpa": q_used,
        "capacity_pressure_limit_kpa": (qult / fs if ultimate_bearing_kpa is not None else None),
        "capacity_limit_governs": bool(ultimate_bearing_kpa is not None and qult / fs < q),
        "minimum_usace_static_bearing_fs": 3.0,
        "meets_usace_static_bearing_fs": fs >= 3.0,
        "net_pressure_increment_kpa": q_net,
        "E1_kpa": E1, "E2_kpa": E2, "E345_kpa": E345,
        "E678_kpa": E678, "E916_kpa": E916,
        "Ed_kpa": Ed, "Ec_kpa": Ec, "alpha_d": alpha_d, "rock_condition": rock_condition,
        "alpha_c": alpha_c, "lambda_d": ld, "lambda_c": lc,
        "group_harmonic_means_kpa": harmonic,
        "method": ("USACE EM 1110-1-1905 (2025), Ménard-Rousseau PMT, Eqs. 7-11/7-12, Tables 7-5/7-6" if soft_layers else "USACE EM 1110-1-1905 (2025), Ménard-Rousseau PMT, Eq. 7-11 and Table 7-5"),
        "limitations": "深層均質部分依 Eq. 7-11；若有軟弱／鬆散夾層，僅計入輸入且位於矩形基礎 2B 或條形基礎 6B 範圍內的 Eq. 7-12 修正。非圓形基礎 λd/λc 必須由 Figure 7-11 讀取；岩石 α 依 Table 7-6 岩體破碎／風化分類。PMT 設計壓力不可超過屈服壓力 Py；未包含地震沉陷。"
    }

def schmertmann_cpt_settlement_2025(*, layers, footing_width_m, footing_length_m,
                                    gross_pressure_kpa, base_effective_stress_kpa,
                                    peak_effective_stress_kpa, years=50.0,
                                    ultimate_bearing_kpa=None, factor_of_safety=3.0,
                                    footing_type="isolated", soil_applicability_confirmed=False):
    """USACE 2025 Schmertmann CPT settlement, Eqs. 7-16 to 7-26.

    Each layer contains thickness_m and measured cone tip resistance qc_kpa.
    The peak effective stress is supplied at the peak Iz depth (B/2 for
    axisymmetric, B for plane strain; interpolated for rectangular footings).
    """
    B = _finite("基礎短邊 B", footing_width_m)
    L = _finite("基礎長邊 L", footing_length_m)
    q = _finite("基礎底 gross q／qeq", gross_pressure_kpa)
    sigD = _finite("基礎底初始有效應力", base_effective_stress_kpa)
    sigP = _finite("Iz 峰值深度初始有效應力", peak_effective_stress_kpa)
    t = _finite("載重作用時間", years)
    fs = _finite("承載力安全係數", factor_of_safety)
    if B <= 0 or L < B or q <= 0 or sigD < 0 or sigP <= 0 or t <= 0 or fs <= 1.0 or not layers:
        raise ValueError("基礎尺寸、壓力、有效應力、時間或 CPT 分層資料不合理；承載力安全係數 FS 必須大於 1.0")
    if soil_applicability_confirmed is not True:
        raise ValueError("Schmertmann CPT 經驗式僅適用年輕（<100 年）、正常固結、潔淨矽砂；請先確認本次分析符合此適用條件，其他土類不可直接套用")
    if footing_type not in ("isolated", "continuous"):
        raise ValueError("基礎型式須為 isolated 或 continuous")
    if ultimate_bearing_kpa is not None:
        qult = _finite("極限承載力 qult", ultimate_bearing_kpa)
        if qult <= 0:
            raise ValueError("輸入 qult 時必須大於 0")
        q_used = min(q, qult / fs)
    else:
        q_used = q
    q_net = q_used - sigD
    if q_net <= 0:
        raise ValueError("gross q／qeq 不大於基礎底初始有效應力，無正的新增應力")
    ratio = (10.0 if footing_type == "continuous" else min(L / B, 10.0))
    if ratio < 1.0:
        raise ValueError("矩形基礎須 L/B≥1")
    peak_depth = B * (0.5 + 0.5 * (ratio - 1.0) / 9.0)
    Izp = 0.5 + 0.1 * math.sqrt(q_net / sigP)
    C1 = max(0.5, 1.0 - 0.5 * sigD / q_net)
    C2 = 1.0 + 0.2 * math.log10(t / 0.1) if t >= 0.1 else 1.0
    influence_depth = B * (2.0 + 2.0 * (ratio - 1.0) / 9.0)
    depth = 0.0
    rows = []
    for index, row in enumerate(layers, 1):
        required = {"thickness_m", "qc_kpa"}
        missing = required - set(row)
        if missing:
            raise ValueError("CPT 分層資料缺少欄位：" + ", ".join(sorted(missing)))
        H = _finite("CPT 層厚", row["thickness_m"])
        qc = _finite("CPT qc", row["qc_kpa"])
        if H <= 0 or qc <= 0:
            raise ValueError(f"CPT 第 {index} 層厚度與 qc 必須大於 0")
        if depth >= influence_depth - 1e-9:
            break
        H_used = min(H, influence_depth - depth)
        z = depth + H_used / 2.0
        x = z / B
        if x <= 0.5:
            Iza = 0.1 + x * (2.0 * Izp - 0.2)
        else:
            Iza = 0.667 * Izp * (2.0 - x) if x <= 2.0 else 0.0
        if x <= 1.0:
            Izc = 0.2 + x * (Izp - 0.2)
        else:
            Izc = 0.331 * Izp * (4.0 - x) if x <= 4.0 else 0.0
        Iz = Izc if footing_type == "continuous" else (
            Iza + 0.111 * (Izc - Iza) * (ratio - 1.0)
        )
        Es_factor = 3.5 if footing_type == "continuous" else (
            2.5 + (ratio - 1.0) / 9.0
        )
        Es = Es_factor * qc
        settlement_component = Iz * H_used / Es
        rows.append({
            "Layer": row.get("Layer", index), "Depth_center_m": z,
            "Thickness_used_m": H_used, "qc_kPa": qc, "Es_kPa": Es,
            "Iz_axisymmetric": Iza, "Iz_plane_strain": Izc,
            "Iz_used": Iz, "IzH_over_Es": settlement_component,
        })
        depth += H_used
    if depth < influence_depth - 1e-8:
        raise ValueError(
            f"CPT 剖面僅涵蓋 {depth:.2f} m；USACE 2025 Schmertmann 法需涵蓋 "
            f"{influence_depth:.2f} m（依 L/B 與基礎型式計算），不可外插未測土層"
        )
    settlement_mm = C1 * C2 * q_net * sum(x["IzH_over_Es"] for x in rows) * 1000.0
    return {
        "settlement_mm": settlement_mm, "gross_pressure_used_kpa": q_used,
        "capacity_pressure_limit_kpa": (qult / fs if ultimate_bearing_kpa is not None else None),
        "capacity_limit_governs": bool(ultimate_bearing_kpa is not None and qult / fs < q),
        "minimum_usace_static_bearing_fs": 3.0,
        "meets_usace_static_bearing_fs": fs >= 3.0,
        "net_pressure_increment_kpa": q_net, "Iz_peak": Izp,
        "peak_depth_m": peak_depth, "C1_embedment": C1, "C2_creep": C2,
        "influence_depth_required_m": influence_depth, "profile_depth_used_m": depth,
        "layer_results": rows, "soil_applicability_confirmed": True,
        "method": "USACE EM 1110-1-1905 (2025), Schmertmann CPT, Eqs. 7-16 to 7-26",
        "limitations": "適用年輕（<100 年）、正常固結、潔淨矽砂的經驗模數關係；其他土類須有適用性判斷。CPT qc 為實測錐尖阻抗。矩形基礎依 L/B 線性內插 Es 與 Iz；連續基礎採平面應變。未包含地震沉陷或非均質三維土-結構互制。"
    }


def dmt_modulus_settlement_2025(*, layers, footing_width_m, footing_length_m,
                                gross_pressure_kpa, base_effective_stress_kpa,
                                ultimate_bearing_kpa=None, factor_of_safety=3.0,
                                footing_type="isolated"):
    """USACE 2025 DMT incremental constrained-modulus settlement (Eq. 7-10).

    Each row contains depth_center_m, thickness_m and MDMT_kpa. Optional
    I_sigma allows use of a documented stress-influence chart/table value;
    otherwise Boussinesq center stress influence is calculated.
    """
    B = _finite("基礎短邊 B", footing_width_m)
    L = _finite("基礎長邊 L", footing_length_m)
    q = _finite("基礎底 gross q／qeq", gross_pressure_kpa)
    sigD = _finite("基礎底初始有效應力", base_effective_stress_kpa)
    fs = _finite("承載力安全係數", factor_of_safety)
    if B <= 0 or L < B or q <= 0 or sigD < 0 or fs <= 1.0 or not layers:
        raise ValueError("基礎尺寸、gross 壓力或 DMT 模數剖面不合理；承載力安全係數 FS 必須大於 1.0")
    if footing_type not in ("isolated", "continuous"):
        raise ValueError("基礎型式須為 isolated 或 continuous")
    if ultimate_bearing_kpa is not None:
        qult = _finite("極限承載力 qult", ultimate_bearing_kpa)
        if qult <= 0:
            raise ValueError("輸入 qult 時必須大於 0")
        q_used = min(q, qult / fs)
    else:
        q_used = q
    q_net = q_used - sigD
    if q_net <= 0:
        raise ValueError("gross q／qeq 不大於基礎底初始有效應力，無正的新增應力")
    required_depth = (6.0 if footing_type == "continuous" else 2.0) * B
    rows = []
    profile_bottom = 0.0
    for index, row in enumerate(layers, 1):
        H = _finite("DMT 層厚", row.get("thickness_m"))
        z = _finite("DMT 層中心深度", row.get("depth_center_m"))
        M = _finite("DMT constrained modulus MDMT", row.get("MDMT_kpa"))
        if H <= 0 or z < H / 2.0 or M <= 0:
            raise ValueError(f"DMT 第 {index} 層厚度、中心深度或 MDMT 不合理")
        layer_top = z - H / 2.0
        layer_bottom = z + H / 2.0
        continuity_tolerance = 1e-3
        if abs(layer_top - profile_bottom) > continuity_tolerance:
            if layer_top > profile_bottom:
                raise ValueError(
                    f"DMT MDMT 剖面第 {index} 層與前一層之間有 "
                    f"{layer_top - profile_bottom:.3f} m 空缺；必須由基礎底起連續分層，不能略過未測土層"
                )
            raise ValueError(
                f"DMT MDMT 剖面第 {index} 層與前一層重疊或順序錯誤 "
                f"({layer_top:.3f} m < 前層底 {profile_bottom:.3f} m)"
            )
        raw_iz = row.get("I_sigma")
        if raw_iz is not None and not (isinstance(raw_iz, float) and math.isnan(raw_iz)):
            Iz = _finite("DMT 應力影響係數 I_sigma", raw_iz)
        elif footing_type == "continuous":
            a = B / 2.0
            Iz = (2.0 / math.pi) * (math.atan(a / z) + a * z / (a*a + z*z))
        else:
            Iz = boussinesq_rectangular_center_factor(B, L, z)
        if not 0.0 <= Iz <= 1.0:
            raise ValueError(f"DMT 第 {index} 層 I_sigma 必須介於 0 與 1")
        delta_sigma = Iz * q_net
        settlement = delta_sigma / M * H * 1000.0
        profile_bottom = layer_bottom
        rows.append({
            "Layer": row.get("Layer", index), "Depth_center_m": z,
            "Thickness_m": H, "MDMT_kPa": M, "Stress_factor_I_sigma": Iz,
            "Delta_sigma_kPa": delta_sigma, "Settlement_mm": settlement,
        })
    if profile_bottom < required_depth - 1e-8:
        raise ValueError(
            f"DMT 模數剖面僅涵蓋至 {profile_bottom:.2f} m；USACE 2025 至少需涵蓋 "
            f"{required_depth:.2f} m，不可外插未測土層"
        )
    warnings = []
    if rows and rows[-1]["Stress_factor_I_sigma"] >= 0.1 - 1e-9:
        warnings.append(
            f"DMT 剖面末層中心深度 {rows[-1]['Depth_center_m']:.2f} m 的 "
            f"Δσz/q_net={rows[-1]['Stress_factor_I_sigma']:.3f}，尚未低於 0.10。"
            "USACE 2025 表 7-4 Step 2 規定 2B／6B 為最低深度，若更深處的應力增量"
            "仍會造成不可忽略的沉陷增量，應延伸 DMT 分層；此項列為工程審查警示，"
            "不以單一末層中心應力比取代沉陷增量判斷。"
        )
    return {
        "settlement_mm": sum(x["Settlement_mm"] for x in rows),
        "gross_pressure_used_kpa": q_used,
        "capacity_pressure_limit_kpa": (qult / fs if ultimate_bearing_kpa is not None else None),
        "capacity_limit_governs": bool(ultimate_bearing_kpa is not None and qult / fs < q),
        "minimum_usace_static_bearing_fs": 3.0,
        "meets_usace_static_bearing_fs": fs >= 3.0,
        "base_effective_stress_kpa": sigD, "net_pressure_increment_kpa": q_net,
        "influence_depth_required_m": required_depth,
        "profile_depth_used_m": profile_bottom,
        "profile_ends_at_minimum_depth": bool(profile_bottom <= required_depth + 1e-8),
        "layer_results": rows,
        "warnings": warnings,
        "method": "USACE EM 1110-1-1905 (2025), DMT incremental constrained modulus, Eq. 7-10",
        "limitations": "USACE Table 7-4 的 2B／6B 是最低影響深度；若底部 Δσz 尚未可忽略，必須提供更深 DMT 分層。程式納入所有提供的有效分層，不自行假設 2B／6B 即為最終截止深度，也不代替工程師判定應力增量是否可忽略。直接輸入經 DMT 試驗解讀／校正取得的 MDMT；可選擇輸入已核對的 I_sigma，否則採 Boussinesq 矩形基礎中心線或無限長條形基礎解。僅計算 1-D 增量拘束模數沉陷，不含 foundation rigidity、3-D、creep、aging 或 seismic correction。"
    }

def dmt_settlement_2025(*, layers, footing_width_m, footing_length_m,
                        gross_pressure_kpa, base_effective_stress_kpa,
                        ultimate_bearing_kpa=None, factor_of_safety=3.0,
                        footing_type="isolated"):
    """USACE 2025 DMT constrained-modulus settlement (Eqs. 3-41, 4-13:15, 7-10).

    Each layer contains thickness_m, p0_bar, p1_bar, u0_bar and
    sigma_v0_eff_bar. p0/p1 are corrected DMT contact/expansion pressures.
    """
    B = _finite("基礎短邊 B", footing_width_m)
    L = _finite("基礎長邊 L", footing_length_m)
    q = _finite("基礎底 gross q／qeq", gross_pressure_kpa)
    sigD = _finite("基礎底初始有效應力", base_effective_stress_kpa)
    fs = _finite("承載力安全係數", factor_of_safety)
    if B <= 0 or L < B or q <= 0 or sigD < 0 or fs <= 1.0 or not layers:
        raise ValueError("基礎尺寸、gross 壓力與 DMT 分層資料不合理；承載力安全係數 FS 必須大於 1.0")
    if footing_type not in ("isolated", "continuous"):
        raise ValueError("基礎型式須為 isolated 或 continuous")
    if ultimate_bearing_kpa is not None:
        qult = _finite("極限承載力 qult", ultimate_bearing_kpa)
        if qult <= 0:
            raise ValueError("輸入 qult 時必須大於 0")
        q_used = min(q, qult / fs)
    else:
        q_used = q
    q_net = q_used - sigD
    if q_net <= 0:
        raise ValueError("gross q／qeq 不大於基礎底初始有效應力；本方法沒有正的新增垂直應力")
    required_depth = (6.0 if footing_type == "continuous" else 2.0) * B
    depth = 0.0
    results = []
    for index, row in enumerate(layers, 1):
        required = {"thickness_m", "p0_bar", "p1_bar", "u0_bar", "sigma_v0_eff_bar"}
        missing = required - set(row)
        if missing:
            raise ValueError("DMT 分層資料缺少欄位：" + ", ".join(sorted(missing)))
        H = _finite("DMT 層厚", row["thickness_m"])
        p0 = _finite("DMT corrected p0", row["p0_bar"])
        p1 = _finite("DMT corrected p1", row["p1_bar"])
        u0 = _finite("DMT equilibrium u0", row["u0_bar"])
        sv = _finite("DMT initial effective vertical stress", row["sigma_v0_eff_bar"])
        if H <= 0 or p1 <= p0 or p0 <= u0 or sv <= 0:
            raise ValueError(f"DMT 第 {index} 層壓力／厚度不合理；需 H>0、p1>p0>u0 且 σ′v0>0")
        ID = (p1 - p0) / (p0 - u0)
        KD = (p0 - u0) / sv
        if ID <= 0 or KD <= 0:
            raise ValueError(f"DMT 第 {index} 層 ID、KD 必須大於 0")
        ED_bar = 34.7 * (p1 - p0)
        log_kd = math.log10(KD)
        if KD > 10.0:
            RM = 0.32 + 2.18 * log_kd
            rm_branch = "Eq. 3-41d (KD>10)"
        elif ID <= 0.6:
            RM = 0.14 + 2.36 * log_kd
            rm_branch = "Eq. 3-41a (ID≤0.6)"
        elif ID < 3.0:
            RM0 = 0.14 + 0.15 * (ID - 0.6)
            RM = RM0 + (2.5 - RM0) * log_kd
            rm_branch = "Eq. 3-41b (0.6<ID<3)"
        else:
            RM = 0.5 + 2.0 * log_kd
            rm_branch = "Eq. 3-41c (ID≥3)"
        RM = max(0.85, RM)
        ED_kpa = ED_bar * 100.0
        MDMT_kpa = RM * ED_kpa
        z = depth + H / 2.0
        if footing_type == 'continuous':
            half_width = B / 2.0
            Iz = (1.0 if z == 0 else
                  (2.0 / math.pi) * (
                      math.atan(half_width / z)
                      + half_width * z / (half_width * half_width + z * z)
                  ))
        else:
            Iz = boussinesq_rectangular_center_factor(B, L, z)
        delta_sigma = Iz * q_net
        settlement_mm = delta_sigma / MDMT_kpa * H * 1000.0
        results.append({
            "Layer": row.get("Layer", index), "Depth_center_m": z,
            "Thickness_m": H, "ID": ID, "KD": KD, "ED_bar": ED_bar,
            "RM": RM, "RM_branch": rm_branch, "MDMT_kPa": MDMT_kpa,
            "Stress_factor_I_sigma": Iz, "Delta_sigma_kPa": delta_sigma,
            "Settlement_mm": settlement_mm,
        })
        depth += H
    if depth < required_depth - 1e-9:
        raise ValueError(
            f"DMT 剖面僅涵蓋 {depth:.2f} m；USACE 2025 表 7-4 至少需涵蓋 "
            f"{required_depth:.2f} m（{required_depth/B:.0f}B），不可外插未測土層"
        )
    out_of_typical_range = [
        f"第 {row_result['Layer']} 層 KD={row_result['KD']:.2f}"
        for row_result in results
        if not 2.0 <= row_result["KD"] <= 20.0
    ]
    warnings = []
    if results and results[-1]["Stress_factor_I_sigma"] >= 0.1 - 1e-9:
        warnings.append(
            f"DMT 剖面末層中心深度 {results[-1]['Depth_center_m']:.2f} m 的 "
            f"Δσz/q_net={results[-1]['Stress_factor_I_sigma']:.3f}，尚未低於 0.10。"
            "USACE 2025 表 7-4 Step 2 規定 2B／6B 為最低深度，若更深處的應力增量"
            "仍會造成不可忽略的沉陷增量，應延伸 DMT 分層；此項列為工程審查警示，"
            "不以單一末層中心應力比取代沉陷增量判斷。"
        )
    if out_of_typical_range:
        warnings.append(
            "以下 DMT 層的 KD 超出 USACE 2025 §3-9c(2) 所述常見範圍 2–20："
            + "；".join(out_of_typical_range)
            + "。此為典型範圍而非硬性限制；請核對 σ′v0、p0、u0 與現地應力歷史。"
        )
    return {
        "settlement_mm": sum(x["Settlement_mm"] for x in results),
        "gross_pressure_used_kpa": q_used,
        "capacity_pressure_limit_kpa": (qult / fs if ultimate_bearing_kpa is not None else None),
        "capacity_limit_governs": bool(ultimate_bearing_kpa is not None and qult / fs < q),
        "minimum_usace_static_bearing_fs": 3.0,
        "meets_usace_static_bearing_fs": fs >= 3.0,
        "base_effective_stress_kpa": sigD,
        "net_pressure_increment_kpa": q_net,
        "influence_depth_required_m": required_depth,
        "profile_depth_used_m": depth,
        "profile_ends_at_minimum_depth": bool(depth <= required_depth + 1e-8),
        "layer_results": results,
        "method": "USACE EM 1110-1-1905 (2025), Eqs. 3-41, 4-13 to 4-15, 7-10; DMT incremental constrained modulus",
        "limitations": "USACE Table 7-4 的 2B／6B 是最低影響深度；若底部 Δσz 尚未可忽略，必須提供更深 DMT 分層。程式會納入所有提供的有效分層，不自行假設 2B／6B 即為最終截止深度，也不代替工程師判定應力增量是否可忽略。採 Boussinesq 矩形基礎中心線應力影響係數；僅計算 1-D 增量拘束模數沉陷，不含基礎剛性、三維修正、蠕變及震陷。",
        "warnings": warnings
    }

def boussinesq_rectangular_center_factor(width_m, length_m, depth_m):
    """Vertical stress influence factor beneath the center of a uniformly loaded rectangle."""
    B=_finite('基礎寬度 B',width_m); L=_finite('基礎長度 L',length_m); z=_finite('深度 z',depth_m)
    if B<=0 or L<=0 or z<0: raise ValueError('B、L 須大於 0，深度 z 不可為負')
    if z==0: return 1.0
    m=B/(2*z); n=L/(2*z)
    root=math.sqrt(m*m+n*n+1.0)
    numerator=2*m*n*root
    term1=(numerator/(m*m+n*n+m*m*n*n+1.0))*((m*m+n*n+2.0)/(m*m+n*n+1.0))
    term2=math.atan2(numerator,m*m+n*n+1.0-m*m*n*n)
    influence=(term1+term2)/math.pi
    if not 0<influence<=1.0000001: raise ValueError('Boussinesq 應力影響係數計算超出 0–1')
    return min(1.0,influence)

def _layer_stress_factor(B,L,z,method):
    if method=='2:1': return (B*L)/((B+z)*(L+z))
    if method=='Boussinesq': return boussinesq_rectangular_center_factor(B,L,z)
    raise ValueError('應力分布方法須為 2:1 或 Boussinesq')


def consolidation_influence_depth_review(*, footing_width_m, footing_length_m,
                                          profile_bottom_m, stress_method='Boussinesq'):
    """Screen consolidation profile depth against USACE 2025 §6-6(c)/Table 7-3.

    The minimum depth is 2B for rectangular/axisymmetric footings and 6B for
    strip footings (L/B > 10). A deeper profile is flagged when the estimated
    bottom stress influence remains >= 0.1. This is a review warning, not a
    substitute for evaluating the settlement contribution of deeper layers.
    """
    B = _finite('基礎寬度 B', footing_width_m)
    L = _finite('基礎長度 L', footing_length_m)
    depth = _finite('固結剖面底深', profile_bottom_m)
    if B <= 0 or L <= 0 or depth <= 0:
        raise ValueError('基礎尺寸及固結剖面底深必須大於 0')
    B_short = min(B, L)
    L_long = max(B, L)
    is_strip = (L_long / B_short) > 10.0
    minimum_depth = (6.0 if is_strip else 2.0) * B_short
    bottom_factor = _layer_stress_factor(B, L, depth, stress_method)
    warnings = []
    if depth < minimum_depth - 1e-9:
        warnings.append(
            f"固結剖面底深 {depth:.2f} m 未達 USACE 2025 最低影響深度 "
            f"{minimum_depth:.2f} m（{'6B 條形基礎' if is_strip else '2B 獨立／矩形基礎'}）；"
            "請補足下伏分層，或確認剖面底部已達不再顯著壓縮的硬層／基岩。"
        )
    if bottom_factor >= 0.1 - 1e-9:
        warnings.append(
            f"固結剖面底界估算應力影響係數 Iσ={bottom_factor:.3f}，仍未低於 0.10；"
            "下伏土層可能仍有不可忽略的沉陷貢獻，應延伸分層或提出下伏層不壓縮的工程依據。"
        )
    return {
        "profile_bottom_m": depth,
        "minimum_influence_depth_m": minimum_depth,
        "bottom_stress_factor": bottom_factor,
        "footing_type": "continuous" if is_strip else "isolated",
        "warnings": warnings,
    }

def consolidation_settlement_layers(*, layers, footing_width_m, footing_length_m,
                                    net_pressure_kpa, stress_method='Boussinesq'):
    """Sum 1-D primary consolidation settlement over multiple layers."""
    B=_finite('基礎寬度',footing_width_m); L=_finite('基礎長度',footing_length_m)
    q=_finite('淨接觸壓力',net_pressure_kpa)
    if B<=0 or L<=0 or q<0 or not layers: raise ValueError('需提供正值基礎尺寸、非負淨壓力及至少一個壓縮層')
    results=[]
    for i,row in enumerate(layers,1):
        required={'Depth_center_m','Thickness_m','e0','Cc','Cr','Sigma0_kPa','SigmaP_kPa'}
        missing=required-set(row)
        if missing: raise ValueError('分層固結 CSV 缺少欄位：'+', '.join(sorted(missing)))
        z=_finite('Depth_center_m',row['Depth_center_m'])
        H=_finite('Thickness_m',row['Thickness_m'])
        raw_factor=row.get("Stress_factor")
        if raw_factor is not None:
            try:
                missing_factor=math.isnan(float(raw_factor))
            except (TypeError, ValueError):
                missing_factor=False
        else:
            missing_factor=True
        if missing_factor:
            factor=_layer_stress_factor(B,L,z,stress_method)
        else:
            factor=_finite("逐層 Stress_factor",raw_factor)
            if not 0.0 <= factor <= 1.0:
                raise ValueError("逐層 Stress_factor 必須介於 0 與 1")
        ds=q*factor
        r=consolidation_settlement_1d(layer_thickness_m=H,initial_void_ratio=row['e0'],
            compression_index=row['Cc'],recompression_index=row['Cr'],
            initial_effective_stress_kpa=row['Sigma0_kPa'],
            preconsolidation_stress_kpa=row['SigmaP_kPa'],stress_increase_kpa=ds)
        results.append({'Layer':row.get('Layer',i),'Depth_center_m':z,'Thickness_m':H,
            'Stress_factor':factor,'Delta_sigma_kPa':ds,
            'Settlement_mm':r['settlement_mm'],'Regime':r['regime']})
    results.sort(key=lambda x:x['Depth_center_m'])
    if any(results[i]['Depth_center_m']>=results[i+1]['Depth_center_m'] for i in range(len(results)-1)):
        raise ValueError('分層中心深度必須由淺至深且不可重複')
    profile_gap_warnings = []
    for i,row in enumerate(results):
        layer_top = row['Depth_center_m']-row['Thickness_m']/2
        layer_bottom = row['Depth_center_m']+row['Thickness_m']/2
        if layer_top < -1e-9:
            raise ValueError('壓縮層頂面不可位於基礎底以上；請檢查 Depth_center_m 與 Thickness_m')
        if i:
            previous_bottom = results[i-1]['Depth_center_m']+results[i-1]['Thickness_m']/2
            if layer_top < previous_bottom-1e-9:
                raise ValueError('分層厚度互相重疊；請檢查各層中心深度與厚度')
            if layer_top > previous_bottom+1e-9:
                profile_gap_warnings.append(
                    f"第 {row['Layer']} 層與前一層之間有 {layer_top-previous_bottom:.3f} m 未建模間隔；"
                    "該區間未計入主固結沉陷，請確認為可忽略壓縮的土層，否則補入分層資料。"
                )
        elif layer_top > 1e-9:
            profile_gap_warnings.append(
                f"第一個壓縮層頂面位於基礎底下 {layer_top:.3f} m；"
                "基礎底至該層頂面的區間未計入主固結沉陷，請確認該區間可忽略壓縮，否則補入分層資料。"
            )
    profile_bottom = max(row["Depth_center_m"] + row["Thickness_m"] / 2.0 for row in results)
    depth_review = consolidation_influence_depth_review(
        footing_width_m=B, footing_length_m=L,
        profile_bottom_m=profile_bottom, stress_method=stress_method,
    )
    return {'settlement_mm':sum(x['Settlement_mm'] for x in results),
            'layer_results':results,'method':f'分層一維主固結；{stress_method} 應力分布',
            'warnings': depth_review['warnings'] + profile_gap_warnings,
            **{k:v for k,v in depth_review.items() if k!='warnings'}}

def consolidation_allowable_pressure_layers(*, layers, footing_width_m, footing_length_m,
                                            target_settlement_mm, stress_method='Boussinesq',
                                            max_pressure_kpa=5000.0):
    target=_finite('容許主固結沉陷',target_settlement_mm)
    upper=_finite('壓力搜尋上限',max_pressure_kpa)
    if target<=0 or upper<=0: raise ValueError('容許沉陷及壓力搜尋上限須大於 0')
    lo,hi=0.0,upper
    for _ in range(90):
        mid=(lo+hi)/2
        r=consolidation_settlement_layers(layers=layers,footing_width_m=footing_width_m,
            footing_length_m=footing_length_m,net_pressure_kpa=mid,stress_method=stress_method)
        if r['settlement_mm']<=target: lo=mid
        else: hi=mid
    at_limit=consolidation_settlement_layers(layers=layers,footing_width_m=footing_width_m,
        footing_length_m=footing_length_m,net_pressure_kpa=upper,stress_method=stress_method)
    final=consolidation_settlement_layers(layers=layers,footing_width_m=footing_width_m,
        footing_length_m=footing_length_m,net_pressure_kpa=lo,stress_method=stress_method)
    return {'qa_primary_consolidation_kpa':lo,'search_limit_reached':at_limit['settlement_mm']<=target,
            'settlement_mm':final['settlement_mm'],'layer_results':final['layer_results'],
            'profile_bottom_m':final['profile_bottom_m'],
            'minimum_influence_depth_m':final['minimum_influence_depth_m'],
            'bottom_stress_factor':final['bottom_stress_factor'],
            'footing_type':final['footing_type'],'warnings':final['warnings'],
            'method':final['method']}
