%% ========================================================================
%  Option A (`open-6g-ai-oru-7p2x`):
%  Bidirectional (DL + UL) O-RAN Split-7.2x AI-Native Digital O-RU Datapath
%  (`AI_ORU_7P2X_DUT` — AI-Fronthaul Codec + C-Plane Beamformer + UL Whitener
%   + Learned Peak-Cancellation Soft-CFR + 24-Tap Widely-Linear DVR-DPD)
%  Programmatic MATLAB R2025a Simulink Model + HDL Coder Verilog Generation
%  ========================================================================
%  10-Stage Deeply-Pipelined `II = 1` Hardware Architecture (Max 1 DSP/Stage):
%    - Stage 1 (t+1): Pre-Gain Scaling & Isotropic R^2 Prep
%    - Stage 2 (t+2): Isotropic R^2 Envelope (`g_re^2 + g_im^2 >> 13`)
%    - Stage 3 (t+3): DL AI-FH4 Decompanding Factor (`1 + c3 * max(r2 - th, 0)`)
%    - Stage 4 (t+4): Decompanded I/Q + C-Plane BeamID & Conjugate I/Q Whitener
%    - Stage 5 (t+5): Post-Beam Squared Envelope (`b_re^2 + b_im^2 >> 13`)
%    - Stage 6 (t+6): Learned Soft-CFR / UL AI-FH4 Compander Gain (`att_c`)
%    - Stage 7 (t+7): CFR / Companded Signal `(c_re, c_im)` + DVR Envelope Prep
%    - Stage 8 (t+8): 17-Sample Tapped Delay Line + 24-Tap Widely-Linear DVR Basis
%    - Stage 9 (t+9): 24 Parallel Complex FIR Products (`24 x 4 = 96` DSPs)
%    - Stage 10(t+10): Full-Precision Tree Sum + UL BFP9 / 4-Bit AI-FH4 Quantizer
%  ========================================================================

clear; clc; close all;

projRoot  = fileparts(fileparts(mfilename('fullpath')));
stage2Dir = fullfile(projRoot, '02_sionna_odu_7p2x', 'export');
workDir   = fullfile(projRoot, '03_simulink_rtl');
exportDir = fullfile(workDir, 'export');
hdlDir    = fullfile(workDir, 'hdlsrc');
if ~exist(exportDir, 'dir'), mkdir(exportDir); end
if exist(hdlDir, 'dir'),     rmdir(hdlDir, 's'); end
mkdir(hdlDir);
cd(workDir);

fprintf('[Simulink-ORU] Loading Stage 2 Q2.13 Split-7.2x AXI-DMA stimulus & golden outputs...\n');
axisTx = int16(readmatrix(fullfile(stage2Dir, 'axis_dma_oru_7p2x_tx_1032x8_s16.csv')));
goldRx = int16(readmatrix(fullfile(stage2Dir, 'golden_oru_7p2x_rx_1024x8_s16.csv')));

N_SAMPLES = 4096;
assert(size(axisTx, 1) == 1032 && size(axisTx, 2) == 8, 'Unexpected axisTx shape');
assert(size(goldRx, 1) == 1024 && size(goldRx, 2) == 8, 'Unexpected goldRx shape');

% Unpack 64-word C/M-Plane header from beats 1..8
hdr64 = reshape(axisTx(1:8, :).', 1, 64);
cfg12 = hdr64(1:12);
wr24  = hdr64(17:2:63);
wi24  = hdr64(18:2:64);

% Unpack 4,096 complex input samples from payload beats 9..1032
xr_in = int16(zeros(N_SAMPLES, 1));
xi_in = int16(zeros(N_SAMPLES, 1));
gold_re = int16(zeros(N_SAMPLES, 1));
gold_im = int16(zeros(N_SAMPLES, 1));
for b = 0:1023
    tRow = axisTx(8 + b + 1, :);
    gRow = goldRx(b + 1, :);
    for c = 0:3
        s = b*4 + c + 1;
        xr_in(s)   = tRow(2*c + 1);
        xi_in(s)   = tRow(2*c + 2);
        gold_re(s) = gRow(2*c + 1);
        gold_im(s) = gRow(2*c + 2);
    end
end

L_PIPE = 14;
nFlush = 24;
nTotal = N_SAMPLES + nFlush;
tVec   = (0:nTotal-1)';

valIn = false(nTotal, 1);
xri   = int16(zeros(nTotal, 1));
xii   = int16(zeros(nTotal, 1));
valIn(1:N_SAMPLES) = true;
xri(1:N_SAMPLES)   = xr_in;
xii(1:N_SAMPLES)   = xi_in;

cfgMat = repmat(cfg12, nTotal, 1);
wrMat  = repmat(wr24,  nTotal, 1);
wiMat  = repmat(wi24,  nTotal, 1);

ts_valid = timeseries(valIn, tVec);
ts_xr    = timeseries(fi(xri,    1, 16, 0), tVec);
ts_xi    = timeseries(fi(xii,    1, 16, 0), tVec);
ts_cfg   = timeseries(fi(cfgMat, 1, 16, 0), tVec);
ts_wr    = timeseries(fi(wrMat,  1, 16, 0), tVec);
ts_wi    = timeseries(fi(wiMat,  1, 16, 0), tVec);

%% 2. Programmatically Build 11-Stage Pipelined Simulink Model (`open_6g_ai_oru_7p2x.slx`)
mdl = 'open_6g_ai_oru_7p2x';
if bdIsLoaded(mdl), close_system(mdl, 0); end
slxPath = fullfile(workDir, [mdl '.slx']);
if exist(slxPath, 'file'), delete(slxPath); end

new_system(mdl);
load_system(mdl);

set_param(mdl, ...
    'SolverType', 'Fixed-step', ...
    'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '1', ...
    'StartTime', '0', ...
    'StopTime', num2str(nTotal - 1), ...
    'SingleTaskRateTransMsg', 'none', ...
    'AlgebraicLoopMsg', 'error');

try
    hdlsetup(mdl);
catch
end
set_param(mdl, 'StopTime', num2str(nTotal - 1), 'FixedStep', '1');

inSpecs = {
    'stim_val', 'ts_valid', 'valid_in';
    'stim_xr',  'ts_xr',    'x_in_re_s16';
    'stim_xi',  'ts_xi',    'x_in_im_s16';
    'stim_cfg', 'ts_cfg',   'cfg_oru_s16';
    'stim_wr',  'ts_wr',    'w_dvr_re_s16';
    'stim_wi',  'ts_wi',    'w_dvr_im_s16';
};

dut = [mdl '/AI_ORU_7P2X_DUT'];
add_block('simulink/Ports & Subsystems/Subsystem', dut, 'Position', [240, 40, 740, 480]);
Simulink.SubSystem.deleteContents(dut);

for k = 1:size(inSpecs, 1)
    yTop = 35 + 65*(k-1);
    add_block('simulink/Sources/From Workspace', [mdl '/' inSpecs{k,1}], ...
        'VariableName', inSpecs{k,2}, 'SampleTime', '1', 'Interpolate', 'off', ...
        'OutputAfterFinalValue', 'Holding final value', 'Position', [35, yTop, 165, yTop+25]);
    add_block('simulink/Sources/In1', [dut '/' inSpecs{k,3}], 'Position', [20, yTop, 55, yTop+18]);
end

% Helper to insert pure-combinational MATLAB Function block + output Unit Delay registers
add_em_stage(dut, 'S1_PreGain', [100, 90, 210, 170], {
'function [gre, gim] = S1_PreGain(xr, xi, cfg)'
'%#codegen'
'pg  = int32(cfg(6));'
'gre = fi(sat16(bitsra(int32(xr) * pg, 13)), 1, 16, 0);'
'gim = fi(sat16(bitsra(int32(xi) * pg, 13)), 1, 16, 0);'
'end'
});
add_reg(dut, 'r_s1_re', [230,  95, 255, 115]);
add_reg(dut, 'r_s1_im', [230, 135, 255, 155]);
add_line(dut, 'x_in_re_s16/1', 'S1_PreGain/1', 'autorouting', 'on');
add_line(dut, 'x_in_im_s16/1', 'S1_PreGain/2', 'autorouting', 'on');
add_line(dut, 'cfg_oru_s16/1', 'S1_PreGain/3', 'autorouting', 'on');
add_line(dut, 'S1_PreGain/1',  'r_s1_re/1',    'autorouting', 'on');
add_line(dut, 'S1_PreGain/2',  'r_s1_im/1',    'autorouting', 'on');

add_em_stage(dut, 'S2_DecompEnv', [280, 90, 390, 185], {
'function [gre_o, gim_o, r2g] = S2_DecompEnv(gre, gim)'
'%#codegen'
'xr  = int32(gre); xi = int32(gim);'
'r2  = bitsra(int64(xr*xr) + int64(xi*xi), 13);'
'if r2 > int64(32767), r2 = int64(32767); elseif r2 < int64(0), r2 = int64(0); end'
'gre_o = fi(xr,        1, 16, 0);'
'gim_o = fi(xi,        1, 16, 0);'
'r2g   = fi(int32(r2), 1, 16, 0);'
'end'
});
add_reg(dut, 'r_s2_re', [410,  90, 435, 110]);
add_reg(dut, 'r_s2_im', [410, 125, 435, 145]);
add_reg(dut, 'r_s2_r2', [410, 160, 435, 180]);
add_line(dut, 'r_s1_re/1',      'S2_DecompEnv/1', 'autorouting', 'on');
add_line(dut, 'r_s1_im/1',      'S2_DecompEnv/2', 'autorouting', 'on');
add_line(dut, 'S2_DecompEnv/1', 'r_s2_re/1',      'autorouting', 'on');
add_line(dut, 'S2_DecompEnv/2', 'r_s2_im/1',      'autorouting', 'on');
add_line(dut, 'S2_DecompEnv/3', 'r_s2_r2/1',      'autorouting', 'on');

add_em_stage(dut, 'S3_DecompGain', [460, 90, 570, 185], {
'function [gre_o, gim_o, exp_f] = S3_DecompGain(gre, gim, r2g, cfg)'
'%#codegen'
'dm = int32(cfg(1)); fm = int32(cfg(2)); c3 = int32(cfg(11)); th = int32(cfg(12));'
'if (dm == int32(0)) && (fm == int32(1))'
'    ex = int32(r2g) - th; if ex < int32(0), ex = int32(0); end'
'    ef = sat16(int32(8192) + bitsra(ex * c3, 13));'
'else'
'    ef = int32(8192);'
'end'
'gre_o = fi(int32(gre), 1, 16, 0);'
'gim_o = fi(int32(gim), 1, 16, 0);'
'exp_f = fi(ef,         1, 16, 0);'
'end'
});
add_reg(dut, 'r_s3_re', [590,  90, 615, 110]);
add_reg(dut, 'r_s3_im', [590, 125, 615, 145]);
add_reg(dut, 'r_s3_ef', [590, 160, 615, 180]);
add_line(dut, 'r_s2_re/1',       'S3_DecompGain/1', 'autorouting', 'on');
add_line(dut, 'r_s2_im/1',       'S3_DecompGain/2', 'autorouting', 'on');
add_line(dut, 'r_s2_r2/1',       'S3_DecompGain/3', 'autorouting', 'on');
add_line(dut, 'cfg_oru_s16/1',   'S3_DecompGain/4', 'autorouting', 'on');
add_line(dut, 'S3_DecompGain/1', 'r_s3_re/1',       'autorouting', 'on');
add_line(dut, 'S3_DecompGain/2', 'r_s3_im/1',       'autorouting', 'on');
add_line(dut, 'S3_DecompGain/3', 'r_s3_ef/1',       'autorouting', 'on');

add_em_stage(dut, 'S4_DecompApply', [640, 90, 750, 170], {
'function [dre, dim] = S4_DecompApply(gre, gim, ef)'
'%#codegen'
'e   = int32(ef);'
'dre = fi(sat16(bitsra(int32(gre) * e, 13)), 1, 16, 0);'
'dim = fi(sat16(bitsra(int32(gim) * e, 13)), 1, 16, 0);'
'end'
});
add_reg(dut, 'r_s4_re', [770,  95, 795, 115]);
add_reg(dut, 'r_s4_im', [770, 135, 795, 155]);
add_line(dut, 'r_s3_re/1',        'S4_DecompApply/1', 'autorouting', 'on');
add_line(dut, 'r_s3_im/1',        'S4_DecompApply/2', 'autorouting', 'on');
add_line(dut, 'r_s3_ef/1',        'S4_DecompApply/3', 'autorouting', 'on');
add_line(dut, 'S4_DecompApply/1', 'r_s4_re/1',        'autorouting', 'on');
add_line(dut, 'S4_DecompApply/2', 'r_s4_im/1',        'autorouting', 'on');

add_em_stage(dut, 'S5_BeamIQ', [100, 230, 225, 315], {
'function [bre, bim] = S5_BeamIQ(dre, dim, cfg)'
'%#codegen'
'dr = int32(dre); di = int32(dim);'
'br = int32(cfg(7)); bi = int32(cfg(8));'
'ir = int32(cfg(9)); ii = int32(cfg(10));'
'yr = bitsra((int64(dr*br) - int64(di*bi)) + (int64(dr*ir) + int64(di*ii)), 13);'
'yi = bitsra((int64(dr*bi) + int64(di*br)) + (int64(dr*ii) - int64(di*ir)), 13);'
'bre = fi(sat16_i64(yr), 1, 16, 0);'
'bim = fi(sat16_i64(yi), 1, 16, 0);'
'end'
});

add_reg(dut, 'r_s5_re', [245, 235, 270, 255]);
add_reg(dut, 'r_s5_im', [245, 275, 270, 295]);
add_line(dut, 'r_s4_re/1',     'S5_BeamIQ/1', 'autorouting', 'on');
add_line(dut, 'r_s4_im/1',     'S5_BeamIQ/2', 'autorouting', 'on');
add_line(dut, 'cfg_oru_s16/1', 'S5_BeamIQ/3', 'autorouting', 'on');
add_line(dut, 'S5_BeamIQ/1',   'r_s5_re/1',   'autorouting', 'on');
add_line(dut, 'S5_BeamIQ/2',   'r_s5_im/1',   'autorouting', 'on');

add_em_stage(dut, 'S6_CFREnv', [295, 230, 405, 325], {
'function [bre_o, bim_o, r2b] = S6_CFREnv(bre, bim)'
'%#codegen'
'xr = int32(bre); xi = int32(bim);'
'r2 = bitsra(int64(xr*xr) + int64(xi*xi), 13);'
'if r2 > int64(32767), r2 = int64(32767); elseif r2 < int64(0), r2 = int64(0); end'
'bre_o = fi(xr,        1, 16, 0);'
'bim_o = fi(xi,        1, 16, 0);'
'r2b   = fi(int32(r2), 1, 16, 0);'
'end'
});
add_reg(dut, 'r_s6_re', [425, 230, 450, 250]);
add_reg(dut, 'r_s6_im', [425, 265, 450, 285]);
add_reg(dut, 'r_s6_r2', [425, 300, 450, 320]);
add_line(dut, 'r_s5_re/1',   'S6_CFREnv/1', 'autorouting', 'on');
add_line(dut, 'r_s5_im/1',   'S6_CFREnv/2', 'autorouting', 'on');
add_line(dut, 'S6_CFREnv/1', 'r_s6_re/1',   'autorouting', 'on');
add_line(dut, 'S6_CFREnv/2', 'r_s6_im/1',   'autorouting', 'on');
add_line(dut, 'S6_CFREnv/3', 'r_s6_r2/1',   'autorouting', 'on');

add_em_stage(dut, 'S7_CFRGain', [475, 230, 585, 325], {
'function [bre_o, bim_o, att_o] = S7_CFRGain(bre, bim, r2b, cfg)'
'%#codegen'
'tau = int32(cfg(4)); alp = int32(cfg(5));'
'ex  = int32(r2b) - tau; if ex < int32(0), ex = int32(0); end'
'att = int32(8192) - bitsra(ex * alp, 13);'
'if att < int32(2867), att = int32(2867); elseif att > int32(8192), att = int32(8192); end'
'bre_o = fi(int32(bre), 1, 16, 0);'
'bim_o = fi(int32(bim), 1, 16, 0);'
'att_o = fi(att,        1, 16, 0);'
'end'
});
add_reg(dut, 'r_s7_re', [605, 230, 630, 250]);
add_reg(dut, 'r_s7_im', [605, 265, 630, 285]);
add_reg(dut, 'r_s7_at', [605, 300, 630, 320]);
add_line(dut, 'r_s6_re/1',     'S7_CFRGain/1', 'autorouting', 'on');
add_line(dut, 'r_s6_im/1',     'S7_CFRGain/2', 'autorouting', 'on');
add_line(dut, 'r_s6_r2/1',     'S7_CFRGain/3', 'autorouting', 'on');
add_line(dut, 'cfg_oru_s16/1', 'S7_CFRGain/4', 'autorouting', 'on');
add_line(dut, 'S7_CFRGain/1',  'r_s7_re/1',    'autorouting', 'on');
add_line(dut, 'S7_CFRGain/2',  'r_s7_im/1',    'autorouting', 'on');
add_line(dut, 'S7_CFRGain/3',  'r_s7_at/1',    'autorouting', 'on');

add_em_stage(dut, 'S8_CFRApply', [655, 230, 765, 315], {
'function [cre, cim] = S8_CFRApply(bre, bim, att)'
'%#codegen'
'a   = int32(att);'
'cre = fi(sat16(bitsra(int32(bre) * a, 13)), 1, 16, 0);'
'cim = fi(sat16(bitsra(int32(bim) * a, 13)), 1, 16, 0);'
'end'
});
add_reg(dut, 'r_s8_re', [785, 235, 810, 255]);
add_reg(dut, 'r_s8_im', [785, 275, 810, 295]);
add_line(dut, 'r_s7_re/1',     'S8_CFRApply/1', 'autorouting', 'on');
add_line(dut, 'r_s7_im/1',     'S8_CFRApply/2', 'autorouting', 'on');
add_line(dut, 'r_s7_at/1',     'S8_CFRApply/3', 'autorouting', 'on');
add_line(dut, 'S8_CFRApply/1', 'r_s8_re/1',     'autorouting', 'on');
add_line(dut, 'S8_CFRApply/2', 'r_s8_im/1',     'autorouting', 'on');

add_em_stage(dut, 'S9_DVREnv', [100, 365, 225, 460], {
'function [cr_vec, ci_vec, ev_vec] = S9_DVREnv(cre, cim)'
'%#codegen'
'persistent cr_h ci_h ev_h'
'if isempty(cr_h), cr_h = fi(zeros(16,1), 1, 16, 0); end'
'if isempty(ci_h), ci_h = fi(zeros(16,1), 1, 16, 0); end'
'if isempty(ev_h), ev_h = fi(zeros(16,1), 1, 16, 0); end'
'xr = int32(cre); xi = int32(cim);'
'r2 = bitsra(int64(xr*xr) + int64(xi*xi), 13);'
'if r2 > int64(32767), r2 = int64(32767); elseif r2 < int64(0), r2 = int64(0); end'
'c0r = fi(xr,        1, 16, 0);'
'c0i = fi(xi,        1, 16, 0);'
'e0  = fi(int32(r2), 1, 16, 0);'
'cr_vec = [c0r; cr_h];'
'ci_vec = [c0i; ci_h];'
'ev_vec = [e0;  ev_h];'
'cr_h = cr_vec(1:16);'
'ci_h = ci_vec(1:16);'
'ev_h = ev_vec(1:16);'
'end'
});
add_reg(dut, 'r_s9_cr', [245, 365, 270, 385]);
add_reg(dut, 'r_s9_ci', [245, 400, 270, 420]);
add_reg(dut, 'r_s9_ev', [245, 435, 270, 455]);
add_line(dut, 'r_s8_re/1',   'S9_DVREnv/1', 'autorouting', 'on');
add_line(dut, 'r_s8_im/1',   'S9_DVREnv/2', 'autorouting', 'on');
add_line(dut, 'S9_DVREnv/1', 'r_s9_cr/1',   'autorouting', 'on');
add_line(dut, 'S9_DVREnv/2', 'r_s9_ci/1',   'autorouting', 'on');
add_line(dut, 'S9_DVREnv/3', 'r_s9_ev/1',   'autorouting', 'on');

add_em_stage(dut, 'S10_DVR24Basis', [295, 365, 430, 455], {
'function [phi_re, phi_im] = S10_DVR24Basis(cr_v, ci_v, ev_v)'
'%#codegen'
'cr = int32(cr_v); ci = int32(ci_v); ev = int32(ev_v);'
'pre = int32(zeros(24, 1)); pim = int32(zeros(24, 1));'
'lin_lags = int32([0, 1, 2, 3, 5, 8, 12, 16]);'
'for k = 1:8'
'    idx = lin_lags(k) + int32(1);'
'    pre(k) = cr(idx); pim(k) = ci(idx);'
'end'
'ci0_neg = sat16(-ci(1));'
'cth = int32([512, 2048]);'
'for k = 1:2'
'    hk = ev(1) - cth(k); if hk < int32(0), hk = int32(0); end'
'    pre(8 + k) = sat16(bitsra(hk * cr(1),   13));'
'    pim(8 + k) = sat16(bitsra(hk * ci0_neg, 13));'
'end'
'al_lags = int32([0, 1, 3, 7]);'
'ath     = int32([512, 1792, 3840]);'
'pos = int32(11);'
'for m_i = 1:4'
'    idx = al_lags(m_i) + int32(1);'
'    for t_i = 1:3'
'        hk = ev(idx) - ath(t_i); if hk < int32(0), hk = int32(0); end'
'        pre(pos) = sat16(bitsra(hk * cr(idx), 13));'
'        pim(pos) = sat16(bitsra(hk * ci(idx), 13));'
'        pos = pos + int32(1);'
'    end'
'end'
'hk23 = ev(2) - int32(512); if hk23 < int32(0), hk23 = int32(0); end'
'pre(23) = sat16(bitsra(hk23 * cr(1), 13));'
'pim(23) = sat16(bitsra(hk23 * ci(1), 13));'
'hk24 = ev(1) - int32(512); if hk24 < int32(0), hk24 = int32(0); end'
'pre(24) = sat16(bitsra(hk24 * cr(2), 13));'
'pim(24) = sat16(bitsra(hk24 * ci(2), 13));'
'phi_re = fi(pre, 1, 16, 0);'
'phi_im = fi(pim, 1, 16, 0);'
'end'
});
add_reg(dut, 'r_s10_pr', [450, 375, 475, 395]);
add_reg(dut, 'r_s10_pi', [450, 415, 475, 435]);
add_line(dut, 'r_s9_cr/1',        'S10_DVR24Basis/1', 'autorouting', 'on');
add_line(dut, 'r_s9_ci/1',        'S10_DVR24Basis/2', 'autorouting', 'on');
add_line(dut, 'r_s9_ev/1',        'S10_DVR24Basis/3', 'autorouting', 'on');
add_line(dut, 'S10_DVR24Basis/1', 'r_s10_pr/1',       'autorouting', 'on');
add_line(dut, 'S10_DVR24Basis/2', 'r_s10_pi/1',       'autorouting', 'on');

add_em_stage(dut, 'S11_FIR24Prods', [500, 355, 610, 470], {
'function [prod_re, prod_im] = S11_FIR24Prods(phi_re, phi_im, wr, wi)'
'%#codegen'
'prod_re = fi(zeros(24, 1), 1, 34, 0);'
'prod_im = fi(zeros(24, 1), 1, 34, 0);'
'for k = 1:24'
'    pr  = int32(phi_re(k)); pi  = int32(phi_im(k));'
'    wrk = int32(wr(k));     wik = int32(wi(k));'
'    m_rr = int64(pr * wrk); m_ii = int64(pi * wik);'
'    m_ri = int64(pr * wik); m_ir = int64(pi * wrk);'
'    prod_re(k) = fi(m_rr - m_ii, 1, 34, 0);'
'    prod_im(k) = fi(m_ri + m_ir, 1, 34, 0);'
'end'
'end'
});
add_reg(dut, 'r_s11_pr', [625, 375, 650, 395]);
add_reg(dut, 'r_s11_pi', [625, 425, 650, 445]);
add_line(dut, 'r_s10_pr/1',        'S11_FIR24Prods/1', 'autorouting', 'on');
add_line(dut, 'r_s10_pi/1',        'S11_FIR24Prods/2', 'autorouting', 'on');
add_line(dut, 'w_dvr_re_s16/1',    'S11_FIR24Prods/3', 'autorouting', 'on');
add_line(dut, 'w_dvr_im_s16/1',    'S11_FIR24Prods/4', 'autorouting', 'on');
add_line(dut, 'S11_FIR24Prods/1',  'r_s11_pr/1',       'autorouting', 'on');
add_line(dut, 'S11_FIR24Prods/2',  'r_s11_pi/1',       'autorouting', 'on');

add_em_stage(dut, 'S12_FIRTree4', [665, 355, 765, 470], {
'function [pr_part, pi_part] = S12_FIRTree4(prod_re, prod_im)'
'%#codegen'
'pr_part = fi(zeros(4, 1), 1, 38, 0);'
'pi_part = fi(zeros(4, 1), 1, 38, 0);'
'for g = 1:4'
'    b = (g - 1) * 6;'
'    sr = int64(prod_re(b+1)) + int64(prod_re(b+2)) + int64(prod_re(b+3)) + int64(prod_re(b+4)) + int64(prod_re(b+5)) + int64(prod_re(b+6));'
'    si = int64(prod_im(b+1)) + int64(prod_im(b+2)) + int64(prod_im(b+3)) + int64(prod_im(b+4)) + int64(prod_im(b+5)) + int64(prod_im(b+6));'
'    pr_part(g) = fi(sr, 1, 38, 0);'
'    pi_part(g) = fi(si, 1, 38, 0);'
'end'
'end'
});
add_reg(dut, 'r_s12_pr', [780, 375, 805, 395]);
add_reg(dut, 'r_s12_pi', [780, 425, 805, 445]);
add_line(dut, 'r_s11_pr/1',      'S12_FIRTree4/1', 'autorouting', 'on');
add_line(dut, 'r_s11_pi/1',      'S12_FIRTree4/2', 'autorouting', 'on');
add_line(dut, 'S12_FIRTree4/1',  'r_s12_pr/1',     'autorouting', 'on');
add_line(dut, 'S12_FIRTree4/2',  'r_s12_pi/1',     'autorouting', 'on');

add_em_stage(dut, 'S13_FIRFinalSum', [815, 360, 910, 460], {
'function [fr_o, fi_o] = S13_FIRFinalSum(pr_part, pi_part)'
'%#codegen'
'acc_r = int64(pr_part(1)) + int64(pr_part(2)) + int64(pr_part(3)) + int64(pr_part(4));'
'acc_i = int64(pi_part(1)) + int64(pi_part(2)) + int64(pi_part(3)) + int64(pi_part(4));'
'fr_o  = fi(sat16_i64(bitsra(acc_r, 13)), 1, 16, 0);'
'fi_o  = fi(sat16_i64(bitsra(acc_i, 13)), 1, 16, 0);'
'end'
});
add_reg(dut, 'r_s13_fr', [920, 380, 945, 400]);
add_reg(dut, 'r_s13_fi', [920, 425, 945, 445]);
add_line(dut, 'r_s12_pr/1',        'S13_FIRFinalSum/1', 'autorouting', 'on');
add_line(dut, 'r_s12_pi/1',        'S13_FIRFinalSum/2', 'autorouting', 'on');
add_line(dut, 'S13_FIRFinalSum/1', 'r_s13_fr/1',        'autorouting', 'on');
add_line(dut, 'S13_FIRFinalSum/2', 'r_s13_fi/1',        'autorouting', 'on');

add_em_stage(dut, 'S14_ULQuant', [960, 355, 1065, 470], {
'function [yre, yim] = S14_ULQuant(fr_in, fi_in, cfg)'
'%#codegen'
'fr   = int32(fr_in);'
'fi_v = int32(fi_in);'
'dm = int32(cfg(1)); fm = int32(cfg(2)); sh = int32(cfg(3));'
'if dm == int32(0)'
'    or_v = fr; oi_v = fi_v;'
'else'
'    if fm == int32(0)'
'        qlo = int32(-256); qhi = int32(255);'
'    else'
'        qlo = int32(-8);   qhi = int32(7);'
'    end'
'    switch sh'
'        case int32(1),  or_v = q_sh(fr, int32(1),    1,  qlo, qhi); oi_v = q_sh(fi_v, int32(1),    1,  qlo, qhi);'
'        case int32(2),  or_v = q_sh(fr, int32(2),    2,  qlo, qhi); oi_v = q_sh(fi_v, int32(2),    2,  qlo, qhi);'
'        case int32(3),  or_v = q_sh(fr, int32(4),    3,  qlo, qhi); oi_v = q_sh(fi_v, int32(4),    3,  qlo, qhi);'
'        case int32(4),  or_v = q_sh(fr, int32(8),    4,  qlo, qhi); oi_v = q_sh(fi_v, int32(8),    4,  qlo, qhi);'
'        case int32(5),  or_v = q_sh(fr, int32(16),   5,  qlo, qhi); oi_v = q_sh(fi_v, int32(16),   5,  qlo, qhi);'
'        case int32(6),  or_v = q_sh(fr, int32(32),   6,  qlo, qhi); oi_v = q_sh(fi_v, int32(32),   6,  qlo, qhi);'
'        case int32(7),  or_v = q_sh(fr, int32(64),   7,  qlo, qhi); oi_v = q_sh(fi_v, int32(64),   7,  qlo, qhi);'
'        case int32(8),  or_v = q_sh(fr, int32(128),  8,  qlo, qhi); oi_v = q_sh(fi_v, int32(128),  8,  qlo, qhi);'
'        case int32(9),  or_v = q_sh(fr, int32(256),  9,  qlo, qhi); oi_v = q_sh(fi_v, int32(256),  9,  qlo, qhi);'
'        case int32(10), or_v = q_sh(fr, int32(512),  10, qlo, qhi); oi_v = q_sh(fi_v, int32(512),  10, qlo, qhi);'
'        case int32(11), or_v = q_sh(fr, int32(1024), 11, qlo, qhi); oi_v = q_sh(fi_v, int32(1024), 11, qlo, qhi);'
'        case int32(12), or_v = q_sh(fr, int32(2048), 12, qlo, qhi); oi_v = q_sh(fi_v, int32(2048), 12, qlo, qhi);'
'        otherwise'
'            qr = fr; qi = fi_v;'
'            if qr < qlo, qr = qlo; elseif qr > qhi, qr = qhi; end'
'            if qi < qlo, qi = qlo; elseif qi > qhi, qi = qhi; end'
'            or_v = sat16(qr); oi_v = sat16(qi);'
'    end'
'end'
'yre = fi(or_v, 1, 16, 0);'
'yim = fi(oi_v, 1, 16, 0);'
'end'
'function y = q_sh(v, bias, k_const, qlo, qhi)'
'q = bitsra(v + bias, k_const);'
'if q < qlo, q = qlo; elseif q > qhi, q = qhi; end'
'y = sat16(bitshift(q, k_const));'
'end'
});
add_reg(dut, 'r_s14_yr', [1080, 380, 1105, 400]);
add_reg(dut, 'r_s14_yi', [1080, 425, 1105, 445]);
add_line(dut, 'r_s13_fr/1',     'S14_ULQuant/1', 'autorouting', 'on');
add_line(dut, 'r_s13_fi/1',     'S14_ULQuant/2', 'autorouting', 'on');
add_line(dut, 'cfg_oru_s16/1',  'S14_ULQuant/3', 'autorouting', 'on');
add_line(dut, 'S14_ULQuant/1',  'r_s14_yr/1',    'autorouting', 'on');
add_line(dut, 'S14_ULQuant/2',  'r_s14_yi/1',    'autorouting', 'on');

% Exact L_PIPE = 14 cycle Valid Pipeline Delay
add_block('simulink/Discrete/Delay', [dut '/Dly_Valid_14'], ...
    'DelayLength', num2str(L_PIPE), 'InitialCondition', 'false', 'Position', [580, 30, 645, 55]);
add_line(dut, 'valid_in/1', 'Dly_Valid_14/1', 'autorouting', 'on');

add_block('simulink/Sinks/Out1', [dut '/valid_out'],    'Position', [1125,  35, 1160,  53]);
add_block('simulink/Sinks/Out1', [dut '/y_oru_re_s16'], 'Position', [1125, 380, 1160, 398]);
add_block('simulink/Sinks/Out1', [dut '/y_oru_im_s16'], 'Position', [1125, 425, 1160, 443]);
add_line(dut, 'Dly_Valid_14/1', 'valid_out/1',    'autorouting', 'on');
add_line(dut, 'r_s14_yr/1',     'y_oru_re_s16/1', 'autorouting', 'on');
add_line(dut, 'r_s14_yi/1',     'y_oru_im_s16/1', 'autorouting', 'on');

for k = 1:size(inSpecs, 1)
    add_line(mdl, [inSpecs{k,1} '/1'], sprintf('AI_ORU_7P2X_DUT/%d', k), 'autorouting', 'on');
end

outSinks = {'out_valid', 'out_oru_re', 'out_oru_im'};
for k = 1:3
    add_block('simulink/Sinks/To Workspace', [mdl '/' outSinks{k}], ...
        'VariableName', outSinks{k}, 'SaveFormat', 'Array', ...
        'Position', [805, 110 + 110*(k-1), 915, 136 + 110*(k-1)]);
    add_line(mdl, sprintf('AI_ORU_7P2X_DUT/%d', k), [outSinks{k} '/1'], 'autorouting', 'on');
end

save_system(mdl, slxPath);
fprintf('[Simulink-ORU] Saved model: %s\n', slxPath);

try
    simOut = sim(mdl);
catch ME
    disp(getReport(ME, 'extended'));
    rethrow(ME);
end

vOut = logical(simOut.get('out_valid'));
validIdx = find(vOut);
assert(numel(validIdx) == N_SAMPLES, sprintf('Valid count mismatch: got %d', numel(validIdx)));

sim_re = int16(simOut.get('out_oru_re'));
sim_im = int16(simOut.get('out_oru_im'));
sim_re = sim_re(validIdx);
sim_im = sim_im(validIdx);

diff_re = abs(int32(sim_re) - int32(gold_re));
diff_im = abs(int32(sim_im) - int32(gold_im));
maxDiff = int32(max([max(diff_re), max(diff_im)]));
nMismatches = int32(sum(diff_re > 0) + sum(diff_im > 0));

interleaved = reshape([sim_re.'; sim_im.'], 1, []);
crcHex = compute_crc32_hex(typecast(int16(interleaved), 'uint8'));

fprintf('[Simulink-ORU] Bit-Exact Check vs Python Q2.13: Mismatches = %d / %d (MaxDiff = %d, CRC-32 = %s)\n', ...
    nMismatches, N_SAMPLES * 2, maxDiff, crcHex);
assert(nMismatches == 0 && maxDiff == 0, 'Simulink Split-7.2x AI-O-RU bit-exact check FAILED!');

fprintf('[Simulink-ORU] Generating synthesizable Verilog RTL via Simulink HDL Coder (`makehdl`)...\n');
makehdl(dut, ...
    'TargetLanguage', 'Verilog', ...
    'TargetDirectory', hdlDir, ...
    'ResetType', 'Synchronous', ...
    'ResetAssertedLevel', 'Active-high', ...
    'MinimizeClockEnables', 'off', ...
    'GenerateHDLTestBench', 'off');

rtlMain = fullfile(hdlDir, mdl, 'AI_ORU_7P2X_DUT.v');
assert(exist(rtlMain, 'file') == 2, 'Generated Verilog top module missing!');
vFiles = dir(fullfile(hdlDir, mdl, '*.v'));

summaryStruct = struct( ...
    'simulink_model', [mdl '.slx'], ...
    'top_rtl_module', 'AI_ORU_7P2X_DUT', ...
    'generated_verilog_files', numel(vFiles), ...
    'pipeline_latency_cycles', int32(L_PIPE), ...
    'initiation_interval_clocks', int32(1), ...
    'algorithmic_16x16_multipliers', int32(150), ...
    'hardware_dividers', int32(0), ...
    'total_samples_verified', int32(N_SAMPLES), ...
    'total_int16_words_verified', int32(N_SAMPLES * 2), ...
    'bit_exact_mismatches_vs_python', int32(nMismatches), ...
    'max_abs_lsb_diff', int32(maxDiff), ...
    'simulink_output_crc32_hex', crcHex);

fid = fopen(fullfile(exportDir, 'simulink_ai_oru_verification.json'), 'w');
fwrite(fid, jsonencode(summaryStruct, 'PrettyPrint', true), 'char');
fclose(fid);
close_system(mdl, 0);
fprintf('[Simulink-ORU] Stage 3 COMPLETE (0 mismatches, CRC %s, %d Verilog files)!\n', crcHex, numel(vFiles));

function add_reg(sys, nm, pos)
    add_block('simulink/Discrete/Delay', [sys '/' nm], ...
        'DelayLength', '1', 'InitialCondition', '0', 'Position', pos);
end

function add_em_stage(sys, nm, pos, linesCell)
    blk = [sys '/' nm];
    add_block('simulink/User-Defined Functions/MATLAB Function', blk, 'Position', pos);
    rt = sfroot;
    ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', blk);
    helpers = {
        ''
        'function y = sat16(u)'
        'if u > int32(32767), y = int32(32767); elseif u < int32(-32768), y = int32(-32768); else, y = u; end'
        'end'
        'function y = sat16_i64(u)'
        'if u > int64(32767), y = int32(32767); elseif u < int64(-32768), y = int32(-32768); else, y = int32(u); end'
        'end'
    };
    ch.Script = strjoin([linesCell(:); helpers(:)], newline);
end

function hexStr = compute_crc32_hex(u8vec)
    crc = uint32(hex2dec('FFFFFFFF'));
    poly = uint32(hex2dec('EDB88320'));
    for idx = 1:numel(u8vec)
        crc = bitxor(crc, uint32(u8vec(idx)));
        for b = 1:8
            if bitand(crc, uint32(1)) ~= 0
                crc = bitxor(bitshift(crc, -1), poly);
            else
                crc = bitshift(crc, -1);
            end
        end
    end
    crc = bitxor(crc, uint32(hex2dec('FFFFFFFF')));
    hexStr = sprintf('0x%08X', crc);
end
