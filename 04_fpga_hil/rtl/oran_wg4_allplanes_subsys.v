`timescale 1ns / 1ps
// =============================================================================
// Module : oran_wg4_allplanes_subsys
// Project: Open-6G AI-O-RU v2.0 (`open-6g-ai-oru-7p2x`) — Full 4-Plane O-RAN WG4
//          (`O-RAN.WG4.CUS.0-R004-v17.01` & `O-RAN.WG4.CONF.0-R004-v11.00`)
//          On-Fabric Hardware Termination + Real `xfft:9.1` 4096-FFT/IFFT Driver
// Target : Real Digital AUP-ZU3 (AMD Zynq UltraScale+ XCZU3EG-2SFVC784E @ 150 MHz)
//
// Hardware Planes Integrated On-Fabric:
//   1. S-Plane (`EtherType 0x88F7`): Hardware IEEE 1588v2 L2 PTP ingress
//      timestamper, 96-bit (`64b ns + 32b 2^-32 ns`) fractional-NCO PHC, and
//      ITU-T G.8275.1 (`clockClass 6 -> 7 -> 248 -> 6`) holdover state machine.
//   2. C-Plane (`EtherType 0xAEFE, msgType 0x02`): Hardware wire-format parser
//      for Section Types `0` (Idle/Guard), `1` (DL/UL + Cat-B `ExtType=11`
//      Beamforming Weights), & `3` (NR PRACH), DLM Early/On-Time/Late window
//      enforcer, `O(1)` M-Plane epoch barrier, & 128-slot BRAM Grant Pacer.
//   3. U-Plane & Low-PHY (`msgType 0x00` DL & `0x04` UL): Multi-fragment MTU
//      reassembler across 5 codecs (`UNC16`, `BFP14`, `BFP9`, `MuLaw8`, `AI-FH4`),
//      4096-subcarrier READ_FIRST clear-on-read Resource-Grid BRAM (zero-cycle
//      Partial-PRB Zero-Fill & `rb=1` interleave), Xilinx `xfft:9.1` (`4096-pt`
//      IFFT/FFT), `ST3 PRACH` subband energy/peak engine, & TDD/Late-Symbol Mute.
// =============================================================================

module oran_wg4_allplanes_subsys (
    input  wire         aclk,
    input  wire         aresetn,
    input  wire         soft_reset_pm,
    input  wire         trig_absent_up_mute,

    // Wire-Format L2/VLAN/eCPRI/PTP Ingress Stream (128-bit AXI4-Stream)
    input  wire         wg4_active,
    input  wire [127:0] s_axis_tdata,
    input  wire         s_axis_tvalid,
    output wire         s_axis_tready,
    input  wire         s_axis_tlast,
    output wire         wg4_idle,

    // External Xilinx `xfft:9.1` (`4096-pt`) AXI4-Stream Interfaces
    output reg  [15:0]  m_axis_fft_cfg_tdata,
    output reg          m_axis_fft_cfg_tvalid,
    input  wire         m_axis_fft_cfg_tready,

    output reg  [31:0]  m_axis_fft_in_tdata,
    output reg          m_axis_fft_in_tvalid,
    input  wire         m_axis_fft_in_tready,
    output reg          m_axis_fft_in_tlast,

    input  wire [31:0]  s_axis_fft_out_tdata,
    input  wire         s_axis_fft_out_tvalid,
    output wire         s_axis_fft_out_tready,
    input  wire         s_axis_fft_out_tlast,

    // Shared `AI_ORU_7P2X_DUT` Post-IFFT DPD / Pre-FFT I/Q Whitener Hook
    output reg          wg4_use_dut,
    output reg          wg4_dut_dir_ul,
    output reg          wg4_dut_valid_in,
    output reg          wg4_dut_drain_active,
    output reg  signed [15:0] wg4_dut_xr,
    output reg  signed [15:0] wg4_dut_xi,
    input  wire         dut_valid_out,
    input  wire signed [15:0] dut_y_re,
    input  wire signed [15:0] dut_y_im,

    // Output Sample Stream to Shared 128-Bit Output Packer & Elastic FIFO
    input  wire         out_fifo_almost_full,
    output reg          wg4_sample_valid,
    output reg  signed [15:0] wg4_sample_re,
    output reg  signed [15:0] wg4_sample_im,

    // M-Plane & DLM Configuration Registers
    input  wire [8:0]   cfg_carrier_prbs,
    input  wire [3:0]   cfg_mplane_epoch,
    input  wire         cfg_tx_array_en,
    input  wire         cfg_tdd_dl_slot_en,
    input  wire         cfg_bypass_dpd,
    input  wire [11:0]  cfg_fft_scale_sch,
    input  wire         cfg_require_splane_lock,
    input  wire         cfg_ul_iq_whiten_en,
    input  wire [15:0]  cfg_active_eaxc,
    input  wire signed [11:0] cfg_freq_offset_sc,
    input  wire [15:0]  cfg_t2a_min_cp_dl_us,
    input  wire [15:0]  cfg_t2a_max_cp_dl_us,
    input  wire [15:0]  cfg_t2a_min_up_us,
    input  wire [15:0]  cfg_t2a_max_up_us,
    input  wire [15:0]  cfg_t2a_min_cp_ul_us,
    input  wire [15:0]  cfg_t2a_max_cp_ul_us,
    input  wire [15:0]  cfg_arrival_lead_us,
    input  wire [6:0]   cfg_absent_slot_sym,
    input  wire signed [31:0] cfg_phc_trim_s32,
    input  wire [31:0]  cfg_ptp_holdover_cycles,
    input  wire [23:0]  cfg_ptp_sync_timeout_cycles,
    input  wire [7:0]   cfg_ptp_domain,

    // PS Software C-Plane Grant Poke Port (for PS-vs-PL C-Plane Offload Ablation)
    input  wire         ps_grant_poke_stb,
    input  wire [31:0]  ps_grant_poke_w0,
    input  wire [31:0]  ps_grant_poke_w1,

    // Telemetry, PM Counters, S-Plane PHC, Cat-B Ext11, & ST3 PRACH Readbacks
    output reg  [31:0]  pm_rx_total,
    output reg  [31:0]  pm_rx_on_time,
    output reg  [31:0]  pm_rx_early,
    output reg  [31:0]  pm_rx_late,
    output reg  [31:0]  pm_cplane_grants,
    output reg  [31:0]  pm_tx_symbols,
    output reg  [31:0]  pm_muted_late_symbols,
    output reg  [15:0]  pm_seq_gaps,
    output reg  [15:0]  pm_rx_dropped,

    output reg  [63:0]  phc_ns,
    output reg  [1:0]   splane_state,
    output reg  [7:0]   ptp_clock_class,
    output wire         splane_radio_time_valid,
    output reg  [15:0]  ptp_rx_cnt,
    output reg  [31:0]  ptp_last_rx_phc_ns_lo,

    output reg  signed [15:0] ext11_bfw_re_s16,
    output reg  signed [15:0] ext11_bfw_im_s16,
    output reg          ext11_bfw_valid,
    output reg  [31:0]  last_cplane_info,

    output reg  [31:0]  prach_subband_energy,
    output reg  [19:0]  prach_peak_pwr,
    output reg  [11:0]  prach_peak_bin,
    output reg          tdd_tx_active_pin
);

    // =========================================================================
    // 1. Exact Hardware Codec Lookup Functions (AI-FH4 & ITU-T G.711 MuLaw8)
    // =========================================================================
    function signed [15:0] sat16_s32;
        input signed [31:0] x;
        begin
            if (x > 32'sd32767)       sat16_s32 = 16'sd32767;
            else if (x < -32'sd32768) sat16_s32 = -16'sd32768;
            else                      sat16_s32 = x[15:0];
        end
    endfunction

    function signed [15:0] aifh4_spline_lut;
        input [3:0] nib;
        begin
            case (nib)
                4'd 0: aifh4_spline_lut = 16'sd829;
                4'd 1: aifh4_spline_lut = 16'sd2576;
                4'd 2: aifh4_spline_lut = 16'sd4452;
                4'd 3: aifh4_spline_lut = 16'sd6472;
                4'd 4: aifh4_spline_lut = 16'sd8654;
                4'd 5: aifh4_spline_lut = 16'sd11016;
                4'd 6: aifh4_spline_lut = 16'sd13584;
                4'd 7: aifh4_spline_lut = 16'sd16362;
                4'd 8: aifh4_spline_lut = -16'sd16362;
                4'd 9: aifh4_spline_lut = -16'sd13584;
                4'd10: aifh4_spline_lut = -16'sd11016;
                4'd11: aifh4_spline_lut = -16'sd8654;
                4'd12: aifh4_spline_lut = -16'sd6472;
                4'd13: aifh4_spline_lut = -16'sd4452;
                4'd14: aifh4_spline_lut = -16'sd2576;
                4'd15: aifh4_spline_lut = -16'sd829;
                default: aifh4_spline_lut = 16'sd0;
            endcase
        end
    endfunction

    function [17:0] aifh4_scale_lut;
        input [7:0] exp_c;
        begin
            case (exp_c)
                8'd  0: aifh4_scale_lut = 18'd181;
                8'd  1: aifh4_scale_lut = 18'd186;
                8'd  2: aifh4_scale_lut = 18'd192;
                8'd  3: aifh4_scale_lut = 18'd197;
                8'd  4: aifh4_scale_lut = 18'd203;
                8'd  5: aifh4_scale_lut = 18'd209;
                8'd  6: aifh4_scale_lut = 18'd215;
                8'd  7: aifh4_scale_lut = 18'd222;
                8'd  8: aifh4_scale_lut = 18'd228;
                8'd  9: aifh4_scale_lut = 18'd235;
                8'd 10: aifh4_scale_lut = 18'd242;
                8'd 11: aifh4_scale_lut = 18'd249;
                8'd 12: aifh4_scale_lut = 18'd256;
                8'd 13: aifh4_scale_lut = 18'd264;
                8'd 14: aifh4_scale_lut = 18'd271;
                8'd 15: aifh4_scale_lut = 18'd279;
                8'd 16: aifh4_scale_lut = 18'd287;
                8'd 17: aifh4_scale_lut = 18'd296;
                8'd 18: aifh4_scale_lut = 18'd304;
                8'd 19: aifh4_scale_lut = 18'd313;
                8'd 20: aifh4_scale_lut = 18'd323;
                8'd 21: aifh4_scale_lut = 18'd332;
                8'd 22: aifh4_scale_lut = 18'd342;
                8'd 23: aifh4_scale_lut = 18'd352;
                8'd 24: aifh4_scale_lut = 18'd362;
                8'd 25: aifh4_scale_lut = 18'd373;
                8'd 26: aifh4_scale_lut = 18'd384;
                8'd 27: aifh4_scale_lut = 18'd395;
                8'd 28: aifh4_scale_lut = 18'd406;
                8'd 29: aifh4_scale_lut = 18'd418;
                8'd 30: aifh4_scale_lut = 18'd431;
                8'd 31: aifh4_scale_lut = 18'd443;
                8'd 32: aifh4_scale_lut = 18'd456;
                8'd 33: aifh4_scale_lut = 18'd470;
                8'd 34: aifh4_scale_lut = 18'd483;
                8'd 35: aifh4_scale_lut = 18'd497;
                8'd 36: aifh4_scale_lut = 18'd512;
                8'd 37: aifh4_scale_lut = 18'd527;
                8'd 38: aifh4_scale_lut = 18'd542;
                8'd 39: aifh4_scale_lut = 18'd558;
                8'd 40: aifh4_scale_lut = 18'd575;
                8'd 41: aifh4_scale_lut = 18'd592;
                8'd 42: aifh4_scale_lut = 18'd609;
                8'd 43: aifh4_scale_lut = 18'd627;
                8'd 44: aifh4_scale_lut = 18'd645;
                8'd 45: aifh4_scale_lut = 18'd664;
                8'd 46: aifh4_scale_lut = 18'd683;
                8'd 47: aifh4_scale_lut = 18'd703;
                8'd 48: aifh4_scale_lut = 18'd724;
                8'd 49: aifh4_scale_lut = 18'd745;
                8'd 50: aifh4_scale_lut = 18'd767;
                8'd 51: aifh4_scale_lut = 18'd790;
                8'd 52: aifh4_scale_lut = 18'd813;
                8'd 53: aifh4_scale_lut = 18'd837;
                8'd 54: aifh4_scale_lut = 18'd861;
                8'd 55: aifh4_scale_lut = 18'd886;
                8'd 56: aifh4_scale_lut = 18'd912;
                8'd 57: aifh4_scale_lut = 18'd939;
                8'd 58: aifh4_scale_lut = 18'd967;
                8'd 59: aifh4_scale_lut = 18'd995;
                8'd 60: aifh4_scale_lut = 18'd1024;
                8'd 61: aifh4_scale_lut = 18'd1054;
                8'd 62: aifh4_scale_lut = 18'd1085;
                8'd 63: aifh4_scale_lut = 18'd1117;
                8'd 64: aifh4_scale_lut = 18'd1149;
                8'd 65: aifh4_scale_lut = 18'd1183;
                8'd 66: aifh4_scale_lut = 18'd1218;
                8'd 67: aifh4_scale_lut = 18'd1253;
                8'd 68: aifh4_scale_lut = 18'd1290;
                8'd 69: aifh4_scale_lut = 18'd1328;
                8'd 70: aifh4_scale_lut = 18'd1367;
                8'd 71: aifh4_scale_lut = 18'd1407;
                8'd 72: aifh4_scale_lut = 18'd1448;
                8'd 73: aifh4_scale_lut = 18'd1491;
                8'd 74: aifh4_scale_lut = 18'd1534;
                8'd 75: aifh4_scale_lut = 18'd1579;
                8'd 76: aifh4_scale_lut = 18'd1625;
                8'd 77: aifh4_scale_lut = 18'd1673;
                8'd 78: aifh4_scale_lut = 18'd1722;
                8'd 79: aifh4_scale_lut = 18'd1773;
                8'd 80: aifh4_scale_lut = 18'd1825;
                8'd 81: aifh4_scale_lut = 18'd1878;
                8'd 82: aifh4_scale_lut = 18'd1933;
                8'd 83: aifh4_scale_lut = 18'd1990;
                8'd 84: aifh4_scale_lut = 18'd2048;
                8'd 85: aifh4_scale_lut = 18'd2108;
                8'd 86: aifh4_scale_lut = 18'd2170;
                8'd 87: aifh4_scale_lut = 18'd2233;
                8'd 88: aifh4_scale_lut = 18'd2299;
                8'd 89: aifh4_scale_lut = 18'd2366;
                8'd 90: aifh4_scale_lut = 18'd2435;
                8'd 91: aifh4_scale_lut = 18'd2507;
                8'd 92: aifh4_scale_lut = 18'd2580;
                8'd 93: aifh4_scale_lut = 18'd2656;
                8'd 94: aifh4_scale_lut = 18'd2734;
                8'd 95: aifh4_scale_lut = 18'd2814;
                8'd 96: aifh4_scale_lut = 18'd2896;
                8'd 97: aifh4_scale_lut = 18'd2981;
                8'd 98: aifh4_scale_lut = 18'd3069;
                8'd 99: aifh4_scale_lut = 18'd3158;
                8'd100: aifh4_scale_lut = 18'd3251;
                8'd101: aifh4_scale_lut = 18'd3346;
                8'd102: aifh4_scale_lut = 18'd3444;
                8'd103: aifh4_scale_lut = 18'd3545;
                8'd104: aifh4_scale_lut = 18'd3649;
                8'd105: aifh4_scale_lut = 18'd3756;
                8'd106: aifh4_scale_lut = 18'd3866;
                8'd107: aifh4_scale_lut = 18'd3979;
                8'd108: aifh4_scale_lut = 18'd4096;
                8'd109: aifh4_scale_lut = 18'd4216;
                8'd110: aifh4_scale_lut = 18'd4340;
                8'd111: aifh4_scale_lut = 18'd4467;
                8'd112: aifh4_scale_lut = 18'd4598;
                8'd113: aifh4_scale_lut = 18'd4732;
                8'd114: aifh4_scale_lut = 18'd4871;
                8'd115: aifh4_scale_lut = 18'd5014;
                8'd116: aifh4_scale_lut = 18'd5161;
                8'd117: aifh4_scale_lut = 18'd5312;
                8'd118: aifh4_scale_lut = 18'd5468;
                8'd119: aifh4_scale_lut = 18'd5628;
                8'd120: aifh4_scale_lut = 18'd5793;
                8'd121: aifh4_scale_lut = 18'd5962;
                8'd122: aifh4_scale_lut = 18'd6137;
                8'd123: aifh4_scale_lut = 18'd6317;
                8'd124: aifh4_scale_lut = 18'd6502;
                8'd125: aifh4_scale_lut = 18'd6693;
                8'd126: aifh4_scale_lut = 18'd6889;
                8'd127: aifh4_scale_lut = 18'd7090;
                8'd128: aifh4_scale_lut = 18'd7298;
                8'd129: aifh4_scale_lut = 18'd7512;
                8'd130: aifh4_scale_lut = 18'd7732;
                8'd131: aifh4_scale_lut = 18'd7959;
                8'd132: aifh4_scale_lut = 18'd8192;
                8'd133: aifh4_scale_lut = 18'd8432;
                8'd134: aifh4_scale_lut = 18'd8679;
                8'd135: aifh4_scale_lut = 18'd8933;
                8'd136: aifh4_scale_lut = 18'd9195;
                8'd137: aifh4_scale_lut = 18'd9465;
                8'd138: aifh4_scale_lut = 18'd9742;
                8'd139: aifh4_scale_lut = 18'd10027;
                8'd140: aifh4_scale_lut = 18'd10321;
                8'd141: aifh4_scale_lut = 18'd10624;
                8'd142: aifh4_scale_lut = 18'd10935;
                8'd143: aifh4_scale_lut = 18'd11255;
                8'd144: aifh4_scale_lut = 18'd11585;
                8'd145: aifh4_scale_lut = 18'd11925;
                8'd146: aifh4_scale_lut = 18'd12274;
                8'd147: aifh4_scale_lut = 18'd12634;
                8'd148: aifh4_scale_lut = 18'd13004;
                8'd149: aifh4_scale_lut = 18'd13385;
                8'd150: aifh4_scale_lut = 18'd13777;
                8'd151: aifh4_scale_lut = 18'd14181;
                8'd152: aifh4_scale_lut = 18'd14596;
                8'd153: aifh4_scale_lut = 18'd15024;
                8'd154: aifh4_scale_lut = 18'd15464;
                8'd155: aifh4_scale_lut = 18'd15918;
                8'd156: aifh4_scale_lut = 18'd16384;
                8'd157: aifh4_scale_lut = 18'd16864;
                8'd158: aifh4_scale_lut = 18'd17358;
                8'd159: aifh4_scale_lut = 18'd17867;
                8'd160: aifh4_scale_lut = 18'd18390;
                8'd161: aifh4_scale_lut = 18'd18929;
                8'd162: aifh4_scale_lut = 18'd19484;
                8'd163: aifh4_scale_lut = 18'd20055;
                8'd164: aifh4_scale_lut = 18'd20643;
                8'd165: aifh4_scale_lut = 18'd21247;
                8'd166: aifh4_scale_lut = 18'd21870;
                8'd167: aifh4_scale_lut = 18'd22511;
                8'd168: aifh4_scale_lut = 18'd23170;
                8'd169: aifh4_scale_lut = 18'd23849;
                8'd170: aifh4_scale_lut = 18'd24548;
                8'd171: aifh4_scale_lut = 18'd25268;
                8'd172: aifh4_scale_lut = 18'd26008;
                8'd173: aifh4_scale_lut = 18'd26770;
                8'd174: aifh4_scale_lut = 18'd27554;
                8'd175: aifh4_scale_lut = 18'd28362;
                8'd176: aifh4_scale_lut = 18'd29193;
                8'd177: aifh4_scale_lut = 18'd30048;
                8'd178: aifh4_scale_lut = 18'd30929;
                8'd179: aifh4_scale_lut = 18'd31835;
                8'd180: aifh4_scale_lut = 18'd32768;
                8'd181: aifh4_scale_lut = 18'd33728;
                8'd182: aifh4_scale_lut = 18'd34716;
                8'd183: aifh4_scale_lut = 18'd35734;
                8'd184: aifh4_scale_lut = 18'd36781;
                8'd185: aifh4_scale_lut = 18'd37859;
                8'd186: aifh4_scale_lut = 18'd38968;
                8'd187: aifh4_scale_lut = 18'd40110;
                8'd188: aifh4_scale_lut = 18'd41285;
                8'd189: aifh4_scale_lut = 18'd42495;
                8'd190: aifh4_scale_lut = 18'd43740;
                8'd191: aifh4_scale_lut = 18'd45022;
                8'd192: aifh4_scale_lut = 18'd46341;
                8'd193: aifh4_scale_lut = 18'd47699;
                8'd194: aifh4_scale_lut = 18'd49097;
                8'd195: aifh4_scale_lut = 18'd50535;
                8'd196: aifh4_scale_lut = 18'd52016;
                8'd197: aifh4_scale_lut = 18'd53540;
                8'd198: aifh4_scale_lut = 18'd55109;
                8'd199: aifh4_scale_lut = 18'd56724;
                8'd200: aifh4_scale_lut = 18'd58386;
                8'd201: aifh4_scale_lut = 18'd60097;
                8'd202: aifh4_scale_lut = 18'd61858;
                8'd203: aifh4_scale_lut = 18'd63670;
                8'd204: aifh4_scale_lut = 18'd65536;
                8'd205: aifh4_scale_lut = 18'd67456;
                8'd206: aifh4_scale_lut = 18'd69433;
                8'd207: aifh4_scale_lut = 18'd71468;
                8'd208: aifh4_scale_lut = 18'd73562;
                8'd209: aifh4_scale_lut = 18'd75717;
                8'd210: aifh4_scale_lut = 18'd77936;
                8'd211: aifh4_scale_lut = 18'd80220;
                8'd212: aifh4_scale_lut = 18'd82570;
                8'd213: aifh4_scale_lut = 18'd84990;
                8'd214: aifh4_scale_lut = 18'd87480;
                8'd215: aifh4_scale_lut = 18'd90043;
                8'd216: aifh4_scale_lut = 18'd92682;
                8'd217: aifh4_scale_lut = 18'd95398;
                8'd218: aifh4_scale_lut = 18'd98193;
                8'd219: aifh4_scale_lut = 18'd101070;
                8'd220: aifh4_scale_lut = 18'd104032;
                8'd221: aifh4_scale_lut = 18'd107080;
                8'd222: aifh4_scale_lut = 18'd110218;
                8'd223: aifh4_scale_lut = 18'd113448;
                8'd224: aifh4_scale_lut = 18'd116772;
                8'd225: aifh4_scale_lut = 18'd120194;
                8'd226: aifh4_scale_lut = 18'd123715;
                8'd227: aifh4_scale_lut = 18'd127341;
                8'd228: aifh4_scale_lut = 18'd131072;
                8'd229: aifh4_scale_lut = 18'd134913;
                8'd230: aifh4_scale_lut = 18'd138866;
                8'd231: aifh4_scale_lut = 18'd142935;
                8'd232: aifh4_scale_lut = 18'd147123;
                8'd233: aifh4_scale_lut = 18'd151434;
                8'd234: aifh4_scale_lut = 18'd155872;
                8'd235: aifh4_scale_lut = 18'd160439;
                8'd236: aifh4_scale_lut = 18'd165140;
                8'd237: aifh4_scale_lut = 18'd169979;
                8'd238: aifh4_scale_lut = 18'd174960;
                8'd239: aifh4_scale_lut = 18'd180087;
                8'd240: aifh4_scale_lut = 18'd185364;
                8'd241: aifh4_scale_lut = 18'd190795;
                8'd242: aifh4_scale_lut = 18'd196386;
                8'd243: aifh4_scale_lut = 18'd202141;
                8'd244: aifh4_scale_lut = 18'd208064;
                8'd245: aifh4_scale_lut = 18'd214161;
                8'd246: aifh4_scale_lut = 18'd220436;
                8'd247: aifh4_scale_lut = 18'd226895;
                8'd248: aifh4_scale_lut = 18'd233544;
                8'd249: aifh4_scale_lut = 18'd240387;
                8'd250: aifh4_scale_lut = 18'd247431;
                8'd251: aifh4_scale_lut = 18'd254681;
                8'd252: aifh4_scale_lut = 18'd262143;
                8'd253: aifh4_scale_lut = 18'd262143;
                8'd254: aifh4_scale_lut = 18'd262143;
                8'd255: aifh4_scale_lut = 18'd262143;
                default: aifh4_scale_lut = 18'd0;
            endcase
        end
    endfunction

    function [15:0] mulaw_mag_lut;
        input [6:0] mag7;
        begin
            case (mag7)
                7'd  0: mulaw_mag_lut = 16'd0;
                7'd  1: mulaw_mag_lut = 16'd6;
                7'd  2: mulaw_mag_lut = 16'd12;
                7'd  3: mulaw_mag_lut = 16'd18;
                7'd  4: mulaw_mag_lut = 16'd25;
                7'd  5: mulaw_mag_lut = 16'd31;
                7'd  6: mulaw_mag_lut = 16'd38;
                7'd  7: mulaw_mag_lut = 16'd46;
                7'd  8: mulaw_mag_lut = 16'd54;
                7'd  9: mulaw_mag_lut = 16'd62;
                7'd 10: mulaw_mag_lut = 16'd70;
                7'd 11: mulaw_mag_lut = 16'd79;
                7'd 12: mulaw_mag_lut = 16'd88;
                7'd 13: mulaw_mag_lut = 16'd98;
                7'd 14: mulaw_mag_lut = 16'd108;
                7'd 15: mulaw_mag_lut = 16'd119;
                7'd 16: mulaw_mag_lut = 16'd130;
                7'd 17: mulaw_mag_lut = 16'd141;
                7'd 18: mulaw_mag_lut = 16'd153;
                7'd 19: mulaw_mag_lut = 16'd166;
                7'd 20: mulaw_mag_lut = 16'd179;
                7'd 21: mulaw_mag_lut = 16'd193;
                7'd 22: mulaw_mag_lut = 16'd207;
                7'd 23: mulaw_mag_lut = 16'd222;
                7'd 24: mulaw_mag_lut = 16'd238;
                7'd 25: mulaw_mag_lut = 16'd254;
                7'd 26: mulaw_mag_lut = 16'd271;
                7'd 27: mulaw_mag_lut = 16'd289;
                7'd 28: mulaw_mag_lut = 16'd308;
                7'd 29: mulaw_mag_lut = 16'd327;
                7'd 30: mulaw_mag_lut = 16'd348;
                7'd 31: mulaw_mag_lut = 16'd369;
                7'd 32: mulaw_mag_lut = 16'd391;
                7'd 33: mulaw_mag_lut = 16'd414;
                7'd 34: mulaw_mag_lut = 16'd439;
                7'd 35: mulaw_mag_lut = 16'd464;
                7'd 36: mulaw_mag_lut = 16'd490;
                7'd 37: mulaw_mag_lut = 16'd518;
                7'd 38: mulaw_mag_lut = 16'd547;
                7'd 39: mulaw_mag_lut = 16'd577;
                7'd 40: mulaw_mag_lut = 16'd608;
                7'd 41: mulaw_mag_lut = 16'd641;
                7'd 42: mulaw_mag_lut = 16'd676;
                7'd 43: mulaw_mag_lut = 16'd712;
                7'd 44: mulaw_mag_lut = 16'd749;
                7'd 45: mulaw_mag_lut = 16'd788;
                7'd 46: mulaw_mag_lut = 16'd829;
                7'd 47: mulaw_mag_lut = 16'd872;
                7'd 48: mulaw_mag_lut = 16'd916;
                7'd 49: mulaw_mag_lut = 16'd963;
                7'd 50: mulaw_mag_lut = 16'd1012;
                7'd 51: mulaw_mag_lut = 16'd1063;
                7'd 52: mulaw_mag_lut = 16'd1116;
                7'd 53: mulaw_mag_lut = 16'd1171;
                7'd 54: mulaw_mag_lut = 16'd1229;
                7'd 55: mulaw_mag_lut = 16'd1290;
                7'd 56: mulaw_mag_lut = 16'd1353;
                7'd 57: mulaw_mag_lut = 16'd1420;
                7'd 58: mulaw_mag_lut = 16'd1489;
                7'd 59: mulaw_mag_lut = 16'd1561;
                7'd 60: mulaw_mag_lut = 16'd1636;
                7'd 61: mulaw_mag_lut = 16'd1715;
                7'd 62: mulaw_mag_lut = 16'd1797;
                7'd 63: mulaw_mag_lut = 16'd1883;
                7'd 64: mulaw_mag_lut = 16'd1973;
                7'd 65: mulaw_mag_lut = 16'd2067;
                7'd 66: mulaw_mag_lut = 16'd2165;
                7'd 67: mulaw_mag_lut = 16'd2267;
                7'd 68: mulaw_mag_lut = 16'd2374;
                7'd 69: mulaw_mag_lut = 16'd2486;
                7'd 70: mulaw_mag_lut = 16'd2602;
                7'd 71: mulaw_mag_lut = 16'd2724;
                7'd 72: mulaw_mag_lut = 16'd2851;
                7'd 73: mulaw_mag_lut = 16'd2984;
                7'd 74: mulaw_mag_lut = 16'd3123;
                7'd 75: mulaw_mag_lut = 16'd3269;
                7'd 76: mulaw_mag_lut = 16'd3420;
                7'd 77: mulaw_mag_lut = 16'd3579;
                7'd 78: mulaw_mag_lut = 16'd3744;
                7'd 79: mulaw_mag_lut = 16'd3917;
                7'd 80: mulaw_mag_lut = 16'd4097;
                7'd 81: mulaw_mag_lut = 16'd4286;
                7'd 82: mulaw_mag_lut = 16'd4483;
                7'd 83: mulaw_mag_lut = 16'd4689;
                7'd 84: mulaw_mag_lut = 16'd4904;
                7'd 85: mulaw_mag_lut = 16'd5128;
                7'd 86: mulaw_mag_lut = 16'd5363;
                7'd 87: mulaw_mag_lut = 16'd5608;
                7'd 88: mulaw_mag_lut = 16'd5864;
                7'd 89: mulaw_mag_lut = 16'd6131;
                7'd 90: mulaw_mag_lut = 16'd6411;
                7'd 91: mulaw_mag_lut = 16'd6703;
                7'd 92: mulaw_mag_lut = 16'd7008;
                7'd 93: mulaw_mag_lut = 16'd7326;
                7'd 94: mulaw_mag_lut = 16'd7659;
                7'd 95: mulaw_mag_lut = 16'd8006;
                7'd 96: mulaw_mag_lut = 16'd8369;
                7'd 97: mulaw_mag_lut = 16'd8749;
                7'd 98: mulaw_mag_lut = 16'd9145;
                7'd 99: mulaw_mag_lut = 16'd9559;
                7'd100: mulaw_mag_lut = 16'd9991;
                7'd101: mulaw_mag_lut = 16'd10443;
                7'd102: mulaw_mag_lut = 16'd10914;
                7'd103: mulaw_mag_lut = 16'd11407;
                7'd104: mulaw_mag_lut = 16'd11922;
                7'd105: mulaw_mag_lut = 16'd12460;
                7'd106: mulaw_mag_lut = 16'd13022;
                7'd107: mulaw_mag_lut = 16'd13609;
                7'd108: mulaw_mag_lut = 16'd14222;
                7'd109: mulaw_mag_lut = 16'd14862;
                7'd110: mulaw_mag_lut = 16'd15531;
                7'd111: mulaw_mag_lut = 16'd16230;
                7'd112: mulaw_mag_lut = 16'd16960;
                7'd113: mulaw_mag_lut = 16'd17723;
                7'd114: mulaw_mag_lut = 16'd18520;
                7'd115: mulaw_mag_lut = 16'd19352;
                7'd116: mulaw_mag_lut = 16'd20221;
                7'd117: mulaw_mag_lut = 16'd21130;
                7'd118: mulaw_mag_lut = 16'd22078;
                7'd119: mulaw_mag_lut = 16'd23069;
                7'd120: mulaw_mag_lut = 16'd24105;
                7'd121: mulaw_mag_lut = 16'd25186;
                7'd122: mulaw_mag_lut = 16'd26316;
                7'd123: mulaw_mag_lut = 16'd27496;
                7'd124: mulaw_mag_lut = 16'd28729;
                7'd125: mulaw_mag_lut = 16'd30017;
                7'd126: mulaw_mag_lut = 16'd31363;
                7'd127: mulaw_mag_lut = 16'd32768;
                default: mulaw_mag_lut = 16'd0;
            endcase
        end
    endfunction

    function signed [15:0] decode_mulaw8_q13;
        input [7:0] b8;
        input [3:0] sh4;
        reg signed [8:0] s9;
        reg [8:0] abs9;
        reg [6:0] mag7;
        reg [15:0] u_q15;
        reg signed [31:0] scaled;
        reg [3:0] rsh;
        begin
            s9    = $signed(b8);
            abs9  = (s9 < 0) ? (-s9) : s9;
            mag7  = (abs9 > 9'd127) ? 7'd127 : abs9[6:0];
            u_q15 = mulaw_mag_lut(mag7);
            if (sh4 >= 4'd4) begin
                scaled = $signed({16'd0, u_q15}) <<< (sh4 - 4'd4);
            end else begin
                rsh    = 4'd4 - sh4;
                scaled = ($signed({16'd0, u_q15}) + (32'sd1 <<< (rsh - 4'd1))) >>> rsh;
            end
            if (s9 < 0) scaled = -scaled;
            decode_mulaw8_q13 = sat16_s32(scaled);
        end
    endfunction

    // =========================================================================
    // 2. S-Plane Hardware 96-Bit Fractional-NCO PHC & ITU-T G.8275.1 FSM
    // =========================================================================
    localparam [1:0] SP_FREERUN  = 2'd0,
                     SP_LOCKED   = 2'd1,
                     SP_HOLDOVER = 2'd2;

    reg [31:0] phc_subns;
    reg [31:0] ptp_sync_idle_cnt;
    reg [31:0] ptp_holdover_cnt;
    reg        ptp_sync_rx_pulse;
    reg [7:0]  ptp_rx_gm_class;
    reg        ptp_gm_class_upd;

    assign splane_radio_time_valid = (splane_state == SP_LOCKED) || (splane_state == SP_HOLDOVER);

    wire [95:0] phc_nom_inc  = {64'd6, 32'hAAAA_AAAB};
    wire [95:0] phc_trim_ext = {{64{cfg_phc_trim_s32[31]}}, cfg_phc_trim_s32};
    wire [95:0] phc_next     = {phc_ns, phc_subns} + phc_nom_inc + phc_trim_ext;

    always @(posedge aclk) begin
        if (!aresetn) begin
            phc_ns            <= 64'd1_000_000_000;
            phc_subns         <= 32'd0;
            splane_state      <= SP_FREERUN;
            ptp_clock_class   <= 8'd248;
            ptp_sync_idle_cnt <= 32'd0;
            ptp_holdover_cnt  <= 32'd0;
        end else begin
            phc_ns    <= phc_next[95:32];
            phc_subns <= phc_next[31:0];

            if (ptp_gm_class_upd && (ptp_rx_gm_class > 8'd7)) begin
                if (splane_state == SP_LOCKED) begin
                    splane_state     <= SP_HOLDOVER;
                    ptp_clock_class  <= 8'd7;
                    ptp_holdover_cnt <= 32'd0;
                end
            end else if (ptp_sync_rx_pulse) begin
                splane_state      <= SP_LOCKED;
                ptp_clock_class   <= 8'd6;
                ptp_sync_idle_cnt <= 32'd0;
                ptp_holdover_cnt  <= 32'd0;
            end else if (splane_state == SP_LOCKED) begin
                if (ptp_sync_idle_cnt >= {8'd0, cfg_ptp_sync_timeout_cycles}) begin
                    splane_state     <= SP_HOLDOVER;
                    ptp_clock_class  <= 8'd7;
                    ptp_holdover_cnt <= 32'd0;
                end else begin
                    ptp_sync_idle_cnt <= ptp_sync_idle_cnt + 32'd1;
                end
            end else if (splane_state == SP_HOLDOVER) begin
                if (ptp_holdover_cnt >= cfg_ptp_holdover_cycles) begin
                    splane_state    <= SP_FREERUN;
                    ptp_clock_class <= 8'd248;
                end else begin
                    ptp_holdover_cnt <= ptp_holdover_cnt + 32'd1;
                end
            end
        end
    end

    // =========================================================================
    // 3. 128-Slot C-Plane Grant BRAM & 4096-Subcarrier Resource-Grid BRAM
    // =========================================================================
    // Grant entry [63:0]:
    //   [63]    valid
    //   [62:59] epoch[3:0]
    //   [58:56] sec_type[2:0] (0=ST0, 1=ST1, 3=ST3)
    //   [55]    ul_dir
    //   [54]    rb_interleaved
    //   [53:44] start_prbc[9:0]
    //   [43:35] num_prbc[8:0]
    //   [34:27] ud_comp[7:0]
    //   [26:12] beam_id[14:0]
    //   [11:0]  prach_sc0_bin[11:0]
    (* ram_style = "block" *) reg [63:0] cplane_grant_bram [0:127];
    reg        grant_we;
    reg [6:0]  grant_waddr;
    reg [63:0] grant_wdata;
    reg [6:0]  grant_raddr;
    reg [63:0] grant_rdata;

    always @(posedge aclk) begin
        if (grant_we)
            cplane_grant_bram[grant_waddr] <= grant_wdata;
        grant_rdata <= cplane_grant_bram[grant_raddr];
    end

    // 4096-Subcarrier Resource Grid BRAM (`READ_FIRST` for zero-cycle clear-on-read!)
    (* ram_style = "block" *) reg [31:0] re_grid_bram [0:4095];
    reg        grid_we;
    reg [11:0] grid_addr;
    reg [31:0] grid_wdata;
    reg [31:0] grid_rdata;

    // 32-Entry Skid FIFO for UL `AI_ORU_7P2X_DUT` (14-stage I/Q Whitener) -> `xfft:9.1`
    reg [31:0] ul_skid_mem [0:31];
    reg [4:0]  ul_skid_wptr, ul_skid_rptr;
    reg [5:0]  ul_skid_cnt;

    // =========================================================================
    // 4. Unified 4-Plane WG4 State Machine
    // =========================================================================
    localparam [4:0]
        ST_INIT_CLR       = 5'd0,
        ST_IDLE           = 5'd1,
        ST_BEAT1          = 5'd2,
        ST_DRAIN_DROP     = 5'd3,
        ST_PTP_B2         = 5'd4,
        ST_PTP_B3         = 5'd5,
        ST_PTP_B4_DRAIN   = 5'd6,
        ST_CP_B2          = 5'd7,
        ST_CP_B3_DRAIN    = 5'd8,
        ST_CP_COMMIT      = 5'd9,
        ST_UP_B2          = 5'd10,
        ST_UP_UNPACK      = 5'd11,
        ST_UP_NEXT_BEAT   = 5'd12,
        ST_UP_DRAIN_PAD   = 5'd13,
        ST_DL_GRANT_RD1   = 5'd14,
        ST_DL_GRANT_RD2   = 5'd15,
        ST_DL_MUTE_OUT    = 5'd16,
        ST_DL_CFG_IFFT    = 5'd17,
        ST_DL_FEED_IFFT   = 5'd18,
        ST_DL_WAIT_FFT    = 5'd19,
        ST_UL_GRANT_RD1   = 5'd20,
        ST_UL_GRANT_RD2   = 5'd21,
        ST_UL_CFG_FFT     = 5'd22,
        ST_UL_FEED_FFT    = 5'd23,
        ST_UL_WAIT_FFT    = 5'd24,
        ST_CP_TAIL_DRAIN  = 5'd25;

    reg [4:0]  state;
    reg [12:0] clr_cnt;

    assign wg4_idle = (state == ST_IDLE);

    // Ready assertion on `s_axis`
    wire ul_feed_can_accept;
    assign s_axis_tready = aresetn && wg4_active && (
        (state == ST_IDLE) ||
        (state == ST_BEAT1) ||
        (state == ST_DRAIN_DROP) ||
        (state == ST_PTP_B2) ||
        (state == ST_PTP_B3) ||
        (state == ST_PTP_B4_DRAIN) ||
        (state == ST_CP_B2) ||
        (state == ST_CP_B3_DRAIN) ||
        (state == ST_CP_TAIL_DRAIN) ||
        (state == ST_UP_B2) ||
        (state == ST_UP_NEXT_BEAT) ||
        (state == ST_UP_DRAIN_PAD) ||
        ((state == ST_UL_FEED_FFT) && ul_feed_can_accept)
    );
    wire s_fire = wg4_active && s_axis_tvalid && s_axis_tready;

    // Latched PTP fields
    reg [63:0] rx_beat0_phc_ns;
    reg [3:0]  ptp_msg_t;
    reg [7:0]  ptp_dom_r;

    // Latched C-Plane fields
    reg [15:0] cp_eaxc;
    reg        cp_ul;
    reg [5:0]  cp_slot;
    reg [5:0]  cp_sym;
    reg [7:0]  cp_sec_type;
    reg [7:0]  cp_ud_comp;
    reg        cp_rb_int;
    reg [9:0]  cp_start_prb;
    reg [8:0]  cp_num_prb;
    reg [3:0]  cp_num_sym;
    reg        cp_ef;
    reg [14:0] cp_beam_id;
    reg [6:0]  cp_ext_type;
    reg signed [15:0] cp_bfw_re, cp_bfw_im;
    reg [23:0] cp_prach_fo24;
    reg [3:0]  cp_sym_iter;
    reg        cp_dlm_ok;

    // Latched U-Plane fields & 16-byte beat buffer
    reg [15:0] up_eaxc;
    reg [7:0]  up_seq;
    reg        up_seq_init;
    reg [7:0]  up_last_seq;
    reg        up_ebit;
    reg [6:0]  up_subseq;
    reg        up_ul;
    reg [5:0]  up_slot;
    reg [5:0]  up_sym;
    reg        up_rb_int;
    reg [1:0]  up_start_prb_hi;
    reg [9:0]  up_start_prb;
    reg [8:0]  up_num_prb;
    reg [4:0]  up_iq_w;
    reg [3:0]  up_comp_m;
    reg        up_beat_last;
    reg        sym_any_frag_bad;

    reg [127:0] up_beat_buf;
    reg [3:0]   up_byte_ptr;
    wire [7:0]  cur_byte = up_beat_buf[up_byte_ptr * 8 +: 8];

    // PRB Unpacker Registers
    reg [8:0]  prb_idx;
    reg [5:0]  prb_byte_idx;
    reg [3:0]  re_idx;
    reg [4:0]  comp_idx;
    reg        unc_phase;
    reg [7:0]  unc_hi;
    reg [7:0]  prb_exp_u8;
    reg [17:0] prb_sc18;
    reg [31:0] bit_acc;
    reg [5:0]  bit_cnt;
    reg signed [15:0] re_hold_s16;

    // Current subcarrier FFT bin computation:
    // dst_prb = up_start_prb + (prb_idx << up_rb_int)
    // signed_sc = dst_prb * 12 + re_idx - (cfg_carrier_prbs * 6) + cfg_freq_offset_sc
    wire [10:0] dst_prb_w  = {1'b0, up_start_prb} + (up_rb_int ? {prb_idx, 1'b0} : {2'b00, prb_idx});
    wire [14:0] prb_x12_w  = ({4'd0, dst_prb_w} << 3) + ({4'd0, dst_prb_w} << 2);
    wire [14:0] half_sc_w  = ({6'd0, cfg_carrier_prbs} << 2) + ({6'd0, cfg_carrier_prbs} << 1);
    wire signed [15:0] sc_signed_w = $signed({1'b0, prb_x12_w}) + $signed({12'd0, re_idx})
                                   - $signed({1'b0, half_sc_w}) + $signed({{4{cfg_freq_offset_sc[11]}}, cfg_freq_offset_sc});
    wire [11:0] cur_fft_bin = sc_signed_w[11:0];

    // DL IFFT Readout Pipeline (2-cycle BRAM read + ExtType=11 complex beam multiply -> `m_axis_fft_in`)
    reg [12:0] fft_rd_idx;
    reg        fft_rd_v1, fft_rd_last1;
    reg        fft_rd_v2, fft_rd_last2;
    reg signed [15:0] bfw_use_re, bfw_use_im;
    reg signed [15:0] fft_mul_re, fft_mul_im;

    wire fft_pipe_adv = (!m_axis_fft_in_tvalid) || m_axis_fft_in_tready;

    wire        in_dl_feed_ifft = (state == ST_DL_FEED_IFFT);
    wire [11:0] mux_grid_addr   = in_dl_feed_ifft ? fft_rd_idx[11:0] : grid_addr;
    wire        mux_grid_we     = in_dl_feed_ifft ? (fft_pipe_adv && (fft_rd_idx < 13'd4096)) : grid_we;
    wire [31:0] mux_grid_wdata  = in_dl_feed_ifft ? 32'd0 : grid_wdata;

    always @(posedge aclk) begin
        if ((!in_dl_feed_ifft) || fft_pipe_adv) begin
            grid_rdata <= re_grid_bram[mux_grid_addr];
            if (mux_grid_we)
                re_grid_bram[mux_grid_addr] <= mux_grid_wdata;
        end
    end

    // Post-FFT Collector & DPD / PRACH Control
    reg        fft_collect_active;
    reg        fft_collect_is_ul;
    reg        fft_collect_use_dpd;
    reg        fft_collect_prach_en;
    reg [11:0] fft_collect_prach_sc0;
    reg [11:0] fft_out_bin_cnt;
    reg [3:0]  dpd_post_drain_cnt;
    reg        fft_out_done_sticky;

    // UL Time-Domain Unpacker Registers
    reg [5:0]  ul_slot_r, ul_sym_r;
    reg [1:0]  ul_unp_rem;
    reg [10:0] ul_beat_cnt;
    reg signed [15:0] ul_p1_r, ul_p1_i, ul_p2_r, ul_p2_i, ul_p3_r, ul_p3_i;
    reg        ul_p_last;
    reg [12:0] ul_fft_sent_cnt;
    reg [3:0]  ul_dut_drain_cnt;

    assign ul_feed_can_accept = (ul_unp_rem == 2'd0) && (ul_beat_cnt < 11'd1024) &&
                                (cfg_ul_iq_whiten_en ? (ul_skid_cnt < 6'd14) : fft_pipe_adv);

    // Backpressure from Output FIFO into `s_axis_fft_out`
    assign s_axis_fft_out_tready = fft_collect_active && (!out_fifo_almost_full);
    wire fft_out_fire = s_axis_fft_out_tvalid && s_axis_fft_out_tready;

    // Temporary BFP variables inside unpack block
    reg [31:0] bfp_new_acc;
    reg [5:0]  bfp_new_cnt;
    reg [5:0]  bfp_rem;
    reg [15:0] bfp_mask;
    reg [15:0] bfp_u;
    reg signed [15:0] bfp_sext;
    reg signed [31:0] bfp_shifted;
    reg signed [15:0] bfp_val_s16;
    reg [5:0]  prb_target_bytes;
    reg signed [34:0] aifh4_prod_r, aifh4_prod_i;
    reg signed [15:0] aifh4_re_s16, aifh4_im_s16, mulaw_s16;

    // Signed 24-bit PRACH freqOffset (in 0.5*SCS relative to DC) -> starting 4096-FFT bin (2's-complement mod 4096)
    wire signed [24:0] cp_prach_fo_s25  = $signed({cp_prach_fo24[23], cp_prach_fo24});
    wire signed [24:0] cp_prach_sc0_s25 = (cp_prach_fo_s25 >>> 1);
    wire [11:0] cp_prach_sc0_bin_w      = cp_prach_sc0_s25[11:0];

    // Complex Ext11 / Unity Beam Weight Multiply on BRAM Readout
    wire signed [15:0] br_re = $signed(grid_rdata[15:0]);
    wire signed [15:0] br_im = $signed(grid_rdata[31:16]);
    wire signed [32:0] bm_re_p = $signed(br_re) * $signed(bfw_use_re) - $signed(br_im) * $signed(bfw_use_im);
    wire signed [32:0] bm_im_p = $signed(br_re) * $signed(bfw_use_im) + $signed(br_im) * $signed(bfw_use_re);

    // ST3 PRACH Subband Power on `s_axis_fft_out` (explicit 32-bit sign-extension before squaring!)
    wire signed [15:0] fo_re   = $signed(s_axis_fft_out_tdata[15:0]);
    wire signed [15:0] fo_im   = $signed(s_axis_fft_out_tdata[31:16]);
    wire signed [31:0] fo_re32 = {{16{fo_re[15]}}, fo_re};
    wire signed [31:0] fo_im32 = {{16{fo_im[15]}}, fo_im};
    wire [31:0] fo_pwr_raw     = (fo_re32 * fo_re32) + (fo_im32 * fo_im32);
    wire [19:0] fo_pwr_u20     = ((fo_pwr_raw >> 11) > 32'h000F_FFFF) ? 20'hFFFFF : fo_pwr_raw[30:11];
    wire [11:0] prach_rel_bin  = fft_out_bin_cnt - fft_collect_prach_sc0;

    always @(posedge aclk) begin
        if (!aresetn || soft_reset_pm) begin
            state                 <= ST_INIT_CLR;
            clr_cnt               <= 13'd0;
            ptp_sync_rx_pulse     <= 1'b0;
            ptp_gm_class_upd      <= 1'b0;
            ptp_rx_gm_class       <= 8'd6;
            ptp_rx_cnt            <= 16'd0;
            ptp_last_rx_phc_ns_lo <= 32'd0;

            grant_we              <= 1'b0;
            grant_waddr           <= 7'd0;
            grant_wdata           <= 64'd0;
            grant_raddr           <= 7'd0;

            grid_we               <= 1'b0;
            grid_addr             <= 12'd0;
            grid_wdata            <= 32'd0;

            m_axis_fft_cfg_tdata  <= 16'd0;
            m_axis_fft_cfg_tvalid <= 1'b0;
            m_axis_fft_in_tdata   <= 32'd0;
            m_axis_fft_in_tvalid  <= 1'b0;
            m_axis_fft_in_tlast   <= 1'b0;

            wg4_use_dut           <= 1'b0;
            wg4_dut_dir_ul        <= 1'b0;
            wg4_dut_valid_in      <= 1'b0;
            wg4_dut_drain_active  <= 1'b0;
            wg4_dut_xr            <= 16'sd0;
            wg4_dut_xi            <= 16'sd0;

            wg4_sample_valid      <= 1'b0;
            wg4_sample_re         <= 16'sd0;
            wg4_sample_im         <= 16'sd0;

            pm_rx_total           <= 32'd0;
            pm_rx_on_time         <= 32'd0;
            pm_rx_early           <= 32'd0;
            pm_rx_late            <= 32'd0;
            pm_cplane_grants      <= 32'd0;
            pm_tx_symbols         <= 32'd0;
            pm_muted_late_symbols <= 32'd0;
            pm_seq_gaps           <= 16'd0;
            pm_rx_dropped         <= 16'd0;

            ext11_bfw_re_s16      <= 16'sd8192;
            ext11_bfw_im_s16      <= 16'sd0;
            ext11_bfw_valid       <= 1'b0;
            last_cplane_info      <= 32'd0;

            prach_subband_energy  <= 32'd0;
            prach_peak_pwr        <= 20'd0;
            prach_peak_bin        <= 12'd0;
            tdd_tx_active_pin     <= 1'b0;

            up_seq_init           <= 1'b0;
            up_last_seq           <= 8'd0;
            sym_any_frag_bad      <= 1'b0;

            fft_rd_idx            <= 13'd0;
            fft_rd_v1             <= 1'b0;
            fft_rd_last1          <= 1'b0;
            fft_rd_v2             <= 1'b0;
            fft_rd_last2          <= 1'b0;
            bfw_use_re            <= 16'sd8192;
            bfw_use_im            <= 16'sd0;
            fft_mul_re            <= 16'sd0;
            fft_mul_im            <= 16'sd0;

            fft_collect_active    <= 1'b0;
            fft_collect_is_ul     <= 1'b0;
            fft_collect_use_dpd   <= 1'b0;
            fft_collect_prach_en  <= 1'b0;
            fft_collect_prach_sc0 <= 12'd0;
            fft_out_bin_cnt       <= 12'd0;
            dpd_post_drain_cnt    <= 4'd0;
            fft_out_done_sticky   <= 1'b0;

            ul_skid_wptr          <= 5'd0;
            ul_skid_rptr          <= 5'd0;
            ul_skid_cnt           <= 6'd0;
            ul_unp_rem            <= 2'd0;
            ul_beat_cnt           <= 11'd0;
            ul_fft_sent_cnt       <= 13'd0;
            ul_dut_drain_cnt      <= 4'd0;
        end else begin
            // Default single-cycle pulses
            ptp_sync_rx_pulse    <= 1'b0;
            ptp_gm_class_upd     <= 1'b0;
            grant_we             <= 1'b0;
            grid_we              <= 1'b0;
            wg4_dut_valid_in     <= 1'b0;
            wg4_dut_drain_active <= 1'b0;
            wg4_sample_valid     <= 1'b0;

            if (m_axis_fft_cfg_tvalid && m_axis_fft_cfg_tready)
                m_axis_fft_cfg_tvalid <= 1'b0;

            // Optional PS Software C-Plane Grant Poke (for PS-vs-PL Ablation)
            if (ps_grant_poke_stb) begin
                grant_we         <= 1'b1;
                grant_waddr      <= ps_grant_poke_w0[6:0];
                grant_wdata      <= {1'b1, cfg_mplane_epoch, ps_grant_poke_w0[10:8], ps_grant_poke_w0[11],
                                      ps_grant_poke_w0[12], ps_grant_poke_w0[22:13], ps_grant_poke_w0[31:23],
                                      ps_grant_poke_w1[7:0], ps_grant_poke_w1[22:8], 12'd0};
                pm_cplane_grants <= pm_cplane_grants + 32'd1;
            end

            // -----------------------------------------------------------------
            // Concurrent Post-FFT (`s_axis_fft_out`) Collector + DPD / PRACH
            // -----------------------------------------------------------------
            if (fft_collect_active) begin
                if (fft_out_fire) begin
                    // Hardware ST3 PRACH Subband Energy & Peak Detector
                    if (fft_collect_prach_en && (prach_rel_bin < 12'd139)) begin
                        prach_subband_energy <= prach_subband_energy + {12'd0, fo_pwr_u20};
                        if (fo_pwr_u20 > prach_peak_pwr) begin
                            prach_peak_pwr <= fo_pwr_u20;
                            prach_peak_bin <= prach_rel_bin;
                        end
                    end

                    if (fft_collect_use_dpd) begin
                        // Pipe 4096-IFFT time-domain output into 14-stage `AI_ORU_7P2X_DUT` WL-DVR24 GaN DPD
                        wg4_dut_valid_in <= 1'b1;
                        wg4_dut_xr       <= fo_re;
                        wg4_dut_xi       <= fo_im;
                        if (s_axis_fft_out_tlast || (fft_out_bin_cnt == 12'd4095)) begin
                            dpd_post_drain_cnt <= 4'd15;
                        end
                    end else begin
                        // Direct Linear Low-PHY 4096-IFFT (DL) or 4096-FFT (UL) Output
                        wg4_sample_valid <= 1'b1;
                        wg4_sample_re    <= fo_re;
                        wg4_sample_im    <= fo_im;
                        if (s_axis_fft_out_tlast || (fft_out_bin_cnt == 12'd4095)) begin
                            fft_collect_active  <= 1'b0;
                            fft_out_done_sticky <= 1'b1;
                        end
                    end
                    fft_out_bin_cnt <= fft_out_bin_cnt + 12'd1;
                end else if (fft_collect_use_dpd && (dpd_post_drain_cnt != 4'd0)) begin
                    wg4_dut_drain_active <= 1'b1;
                    wg4_dut_xr           <= 16'sd0;
                    wg4_dut_xi           <= 16'sd0;
                    dpd_post_drain_cnt   <= dpd_post_drain_cnt - 4'd1;
                    if (dpd_post_drain_cnt == 4'd1) begin
                        fft_collect_active  <= 1'b0;
                        fft_out_done_sticky <= 1'b1;
                    end
                end

                if (fft_collect_use_dpd && dut_valid_out) begin
                    wg4_sample_valid <= 1'b1;
                    wg4_sample_re    <= dut_y_re;
                    wg4_sample_im    <= dut_y_im;
                end
            end

            // -----------------------------------------------------------------
            // Main 4-Plane WG4 Protocol & Low-PHY FSM
            // -----------------------------------------------------------------
            case (state)
                ST_INIT_CLR: begin
                    grid_we   <= 1'b1;
                    grid_addr <= clr_cnt[11:0];
                    grid_wdata<= 32'd0;
                    if (clr_cnt < 13'd128) begin
                        grant_we    <= 1'b1;
                        grant_waddr <= clr_cnt[6:0];
                        grant_wdata <= 64'd0;
                    end
                    if (clr_cnt == 13'd4095) begin
                        clr_cnt <= 13'd0;
                        state   <= ST_IDLE;
                    end else begin
                        clr_cnt <= clr_cnt + 13'd1;
                    end
                end

                ST_IDLE: begin
                    wg4_use_dut       <= 1'b0;
                    tdd_tx_active_pin <= 1'b0;
                    if (trig_absent_up_mute) begin
                        // Direct hardware test trigger for Absent U-Plane Symbol Mute
                        up_slot          <= {3'd0, cfg_absent_slot_sym[6:4]};
                        up_sym           <= {2'd0, cfg_absent_slot_sym[3:0]};
                        sym_any_frag_bad <= 1'b1;
                        state            <= ST_DL_GRANT_RD1;
                    end else if (s_fire) begin
                        rx_beat0_phc_ns <= phc_ns;
                        if (s_axis_tlast) begin
                            pm_rx_dropped <= pm_rx_dropped + 16'd1;
                            state         <= ST_IDLE;
                        end else begin
                            state <= ST_BEAT1;
                        end
                    end
                end

                ST_BEAT1: begin
                    if (s_fire) begin
                        // Inner EtherType at bytes 16..17 = {tdata[7:0], tdata[15:8]}
                        if ({s_axis_tdata[7:0], s_axis_tdata[15:8]} == 16'h88F7) begin
                            // S-Plane IEEE 1588v2 L2 PTP
                            ptp_msg_t <= s_axis_tdata[19:16];
                            ptp_dom_r <= s_axis_tdata[55:48];
                            if (s_axis_tlast) state <= ST_IDLE;
                            else              state <= ST_PTP_B2;
                        end else if ({s_axis_tdata[7:0], s_axis_tdata[15:8]} == 16'hAEFE) begin
                            // eCPRI v1.x / v2.0 (`ecpriVersion == 1` per eCPRI Table 2 / srsRAN / OCUDU, or `2`)
                            if ((s_axis_tdata[23:20] != 4'h1) && (s_axis_tdata[23:20] != 4'h2)) begin
                                pm_rx_dropped <= pm_rx_dropped + 16'd1;
                                state         <= s_axis_tlast ? ST_IDLE : ST_DRAIN_DROP;
                            end else if (s_axis_tdata[31:24] == 8'h02) begin
                                // C-Plane (`msgType == 0x02`); O-RAN.WG4.CUS.0 §7.5.2.1: dataDirection 0=UL, 1=DL
                                cp_eaxc     <= {s_axis_tdata[55:48], s_axis_tdata[63:56]};
                                cp_ul       <= ~s_axis_tdata[87];
                                cp_slot     <= {s_axis_tdata[99:96], s_axis_tdata[111:110]};
                                cp_sym      <= s_axis_tdata[109:104];
                                cp_sec_type <= s_axis_tdata[127:120];
                                cp_bfw_re   <= 16'sd8192;
                                cp_bfw_im   <= 16'sd0;
                                cp_ef       <= 1'b0;
                                cp_ext_type <= 7'd0;
                                cp_prach_fo24 <= 24'd0;
                                if (s_axis_tlast) begin
                                    pm_rx_dropped <= pm_rx_dropped + 16'd1;
                                    state         <= ST_IDLE;
                                end else begin
                                    state <= ST_CP_B2;
                                end
                            end else if (s_axis_tdata[31:24] == 8'h00) begin
                                // DL U-Plane (`msgType == 0x00`)
                                up_eaxc         <= {s_axis_tdata[55:48], s_axis_tdata[63:56]};
                                up_seq          <= s_axis_tdata[71:64];
                                up_ebit         <= s_axis_tdata[79];
                                up_subseq       <= s_axis_tdata[78:72];
                                up_ul           <= ~s_axis_tdata[87];
                                up_slot         <= {s_axis_tdata[99:96], s_axis_tdata[111:110]};
                                up_sym          <= s_axis_tdata[109:104];
                                // Byte 31 (`tdata[127:120]`): `w0[15:8]` -> bit 3 (`[123]`) is `rb`, bits `[1:0]` (`[121:120]`) are `startPrbu[9:8]`
                                up_rb_int       <= s_axis_tdata[123];
                                up_start_prb_hi <= s_axis_tdata[121:120];

                                if ({s_axis_tdata[55:48], s_axis_tdata[63:56]} != cfg_active_eaxc) begin
                                    pm_rx_dropped <= pm_rx_dropped + 16'd1;
                                    state         <= s_axis_tlast ? ST_IDLE : ST_DRAIN_DROP;
                                end else begin
                                    // Hardware DLM U-Plane Window Check & Sequence Gap Check
                                    pm_rx_total <= pm_rx_total + 32'd1;
                                    if (up_seq_init && (s_axis_tdata[71:64] != (up_last_seq + 8'd1)))
                                        pm_seq_gaps <= pm_seq_gaps + 16'd1;
                                    up_seq_init <= 1'b1;
                                    up_last_seq <= s_axis_tdata[71:64];

                                    if (s_axis_tdata[78:72] == 7'd0)
                                        sym_any_frag_bad <= 1'b0;

                                    if (cfg_arrival_lead_us < cfg_t2a_min_up_us) begin
                                        pm_rx_late       <= pm_rx_late + 32'd1;
                                        sym_any_frag_bad <= 1'b1;
                                    end else if (cfg_arrival_lead_us > cfg_t2a_max_up_us) begin
                                        pm_rx_early      <= pm_rx_early + 32'd1;
                                        sym_any_frag_bad <= 1'b1;
                                    end else begin
                                        pm_rx_on_time <= pm_rx_on_time + 32'd1;
                                    end
                                    state <= s_axis_tlast ? ST_IDLE : ST_UP_B2;
                                end
                            end else if (s_axis_tdata[31:24] == 8'h04) begin
                                // UL Time-Domain Low-PHY / ST3 PRACH Frame (`msgType == 0x04`)
                                if ({s_axis_tdata[55:48], s_axis_tdata[63:56]} != cfg_active_eaxc) begin
                                    pm_rx_dropped <= pm_rx_dropped + 16'd1;
                                    state         <= s_axis_tlast ? ST_IDLE : ST_DRAIN_DROP;
                                end else begin
                                    ul_slot_r   <= {s_axis_tdata[99:96], s_axis_tdata[111:110]};
                                    ul_sym_r    <= s_axis_tdata[109:104];
                                    pm_rx_total <= pm_rx_total + 32'd1;
                                    pm_rx_on_time <= pm_rx_on_time + 32'd1;
                                    state       <= ST_UL_GRANT_RD1;
                                end
                            end else begin
                                pm_rx_dropped <= pm_rx_dropped + 16'd1;
                                state         <= s_axis_tlast ? ST_IDLE : ST_DRAIN_DROP;
                            end
                        end else begin
                            pm_rx_dropped <= pm_rx_dropped + 16'd1;
                            state         <= s_axis_tlast ? ST_IDLE : ST_DRAIN_DROP;
                        end
                    end
                end

                ST_DRAIN_DROP: begin
                    if (s_fire && s_axis_tlast) state <= ST_IDLE;
                end

                // -------------------------------------------------------------
                // S-Plane IEEE 1588v2 L2 (`0x88F7`) Hardware Handler
                // -------------------------------------------------------------
                ST_PTP_B2: begin
                    if (s_fire) begin
                        if (ptp_dom_r != cfg_ptp_domain) begin
                            pm_rx_dropped <= pm_rx_dropped + 16'd1;
                            state         <= s_axis_tlast ? ST_IDLE : ST_DRAIN_DROP;
                        end else begin
                            state <= s_axis_tlast ? ST_IDLE : ST_PTP_B3;
                        end
                    end
                end

                ST_PTP_B3: begin
                    if (s_fire) begin
                        ptp_rx_cnt            <= ptp_rx_cnt + 16'd1;
                        ptp_last_rx_phc_ns_lo <= rx_beat0_phc_ns[31:0];
                        if ((ptp_msg_t == 4'h0) || (ptp_msg_t == 4'h8))
                            ptp_sync_rx_pulse <= 1'b1;
                        if (s_axis_tlast) state <= ST_IDLE;
                        else              state <= ST_PTP_B4_DRAIN;
                    end
                end

                ST_PTP_B4_DRAIN: begin
                    if (s_fire) begin
                        if (ptp_msg_t == 4'hB) begin
                            // Byte 66 (`tdata[23:16]`): grandmasterClockQuality.clockClass
                            ptp_rx_gm_class  <= s_axis_tdata[23:16];
                            ptp_gm_class_upd <= 1'b1;
                        end
                        if (s_axis_tlast) state <= ST_IDLE;
                        else              state <= ST_DRAIN_DROP;
                    end
                end

                // -------------------------------------------------------------
                // C-Plane (`msgType = 0x02`) Parser + DLM + BRAM Grant Pacer
                // -------------------------------------------------------------
                ST_CP_B2: begin
                    if (s_fire) begin
                        if (cp_sec_type == 8'd1) begin
                            // ST1: p[6]=b32 (`tdata[7:0]`), w0=b34..36 (`tdata[23:16]..[39:32]`), numPrbc=b37 (`[47:40]`),
                            //      numSym=b39[3:0] (`[63:56]`), ef_beam=b40..41 (`[71:64],[79:72]`),
                            //      extType=b42[6:0] (`[86:80]`); ExtType=11 BFW[0] follows 8-byte Table 7.7.11.1-1 header at b50..53!
                            cp_ud_comp   <= s_axis_tdata[7:0];
                            cp_rb_int    <= s_axis_tdata[27];
                            cp_start_prb <= {s_axis_tdata[25:24], s_axis_tdata[39:32]};
                            cp_num_prb   <= (s_axis_tdata[47:40] == 8'd0) ? cfg_carrier_prbs : {1'b0, s_axis_tdata[47:40]};
                            cp_num_sym   <= (s_axis_tdata[59:56] == 4'd0) ? 4'd1 : s_axis_tdata[59:56];
                            cp_ef        <= s_axis_tdata[71];
                            cp_beam_id   <= {s_axis_tdata[70:64], s_axis_tdata[79:72]};
                            cp_ext_type  <= s_axis_tdata[86:80];
                        end else begin
                            // ST0 or ST3 (`s_off = 12` -> w0 at b38..40 = `[55:48]..[71:64]`, numPrbc=b41 `[79:72]`,
                            //             numSym=b43[3:0] `[91:88]`, beam=b44..45 `[102:96],[111:104]`, fo_hi=b46..47 `[119:112],[127:120]`)
                            cp_ud_comp    <= s_axis_tdata[47:40];
                            cp_rb_int     <= s_axis_tdata[59];
                            cp_start_prb  <= {s_axis_tdata[57:56], s_axis_tdata[71:64]};
                            cp_num_prb    <= (s_axis_tdata[79:72] == 8'd0) ? cfg_carrier_prbs : {1'b0, s_axis_tdata[79:72]};
                            cp_num_sym    <= (s_axis_tdata[91:88] == 4'd0) ? 4'd1 : s_axis_tdata[91:88];
                            cp_ef         <= 1'b0;
                            cp_beam_id    <= {s_axis_tdata[102:96], s_axis_tdata[111:104]};
                            cp_prach_fo24[23:8] <= {s_axis_tdata[119:112], s_axis_tdata[127:120]};
                        end

                        if (s_axis_tlast) begin
                            cp_sym_iter <= 4'd0;
                            state       <= ST_CP_COMMIT;
                        end else begin
                            state <= ST_CP_B3_DRAIN;
                        end
                    end
                end

                ST_CP_B3_DRAIN: begin
                    if (s_fire) begin
                        if ((cp_sec_type == 8'd1) && cp_ef && (cp_ext_type == 7'd11)) begin
                            // O-RAN.WG4.CUS.0 Table 7.7.11.1-1: b48..49 = bund_beamId, b50..51 = bfwI[0], b52..53 = bfwQ[0]
                            cp_bfw_re <= $signed({s_axis_tdata[23:16], s_axis_tdata[31:24]});
                            cp_bfw_im <= $signed({s_axis_tdata[39:32], s_axis_tdata[47:40]});
                        end else if (cp_sec_type == 8'd3) begin
                            cp_prach_fo24[7:0] <= s_axis_tdata[7:0];
                        end
                        if (s_axis_tlast) begin
                            cp_sym_iter <= 4'd0;
                            state       <= ST_CP_COMMIT;
                        end else begin
                            state <= ST_CP_TAIL_DRAIN;
                        end
                    end
                end

                ST_CP_TAIL_DRAIN: begin
                    if (s_fire && s_axis_tlast) begin
                        cp_sym_iter <= 4'd0;
                        state       <= ST_CP_COMMIT;
                    end
                end

                ST_CP_COMMIT: begin
                    if (cp_sym_iter == 4'd0) begin
                        if (cp_eaxc != cfg_active_eaxc) begin
                            pm_rx_dropped <= pm_rx_dropped + 16'd1;
                            cp_dlm_ok     <= 1'b0;
                            state         <= ST_IDLE;
                        end else begin
                            pm_rx_total <= pm_rx_total + 32'd1;
                            if (cp_ul ? (cfg_arrival_lead_us < cfg_t2a_min_cp_ul_us) : (cfg_arrival_lead_us < cfg_t2a_min_cp_dl_us)) begin
                                pm_rx_late <= pm_rx_late + 32'd1;
                                cp_dlm_ok  <= 1'b0;
                                state      <= ST_IDLE;
                            end else if (cp_ul ? (cfg_arrival_lead_us > cfg_t2a_max_cp_ul_us) : (cfg_arrival_lead_us > cfg_t2a_max_cp_dl_us)) begin
                                pm_rx_early <= pm_rx_early + 32'd1;
                                cp_dlm_ok   <= 1'b0;
                                state       <= ST_IDLE;
                            end else begin
                                pm_rx_on_time    <= pm_rx_on_time + 32'd1;
                                pm_cplane_grants <= pm_cplane_grants + 32'd1;
                                cp_dlm_ok        <= 1'b1;
                                last_cplane_info <= {cp_sec_type[3:0], cp_rb_int, cp_ul, 1'b0, cp_num_prb, 1'b0, cp_beam_id};
                                if ((cp_sec_type == 8'd1) && cp_ef && (cp_ext_type == 7'd11)) begin
                                    ext11_bfw_re_s16 <= cp_bfw_re;
                                    ext11_bfw_im_s16 <= cp_bfw_im;
                                    ext11_bfw_valid  <= 1'b1;
                                end else if (cp_sec_type == 8'd1) begin
                                    ext11_bfw_re_s16 <= 16'sd8192;
                                    ext11_bfw_im_s16 <= 16'sd0;
                                    ext11_bfw_valid  <= 1'b0;
                                end
                                grant_we    <= 1'b1;
                                grant_waddr <= {cp_slot[2:0], cp_sym[3:0]};
                                grant_wdata <= {1'b1, cfg_mplane_epoch, cp_sec_type[2:0], cp_ul, cp_rb_int,
                                                 cp_start_prb, cp_num_prb, cp_ud_comp, cp_beam_id, cp_prach_sc0_bin_w};
                                if (cp_num_sym <= 4'd1) state <= ST_IDLE;
                                else                    cp_sym_iter <= 4'd1;
                            end
                        end
                    end else begin
                        grant_we    <= 1'b1;
                        grant_waddr <= {cp_slot[2:0], cp_sym[3:0] + cp_sym_iter};
                        grant_wdata <= {1'b1, cfg_mplane_epoch, cp_sec_type[2:0], cp_ul, cp_rb_int,
                                         cp_start_prb, cp_num_prb, cp_ud_comp, cp_beam_id, cp_prach_sc0_bin_w};
                        if ((cp_sym_iter + 4'd1) >= cp_num_sym || ((cp_sym[3:0] + cp_sym_iter) == 4'd13))
                            state <= ST_IDLE;
                        else
                            cp_sym_iter <= cp_sym_iter + 4'd1;
                    end
                end

                // -------------------------------------------------------------
                // DL U-Plane (`msgType = 0x00`) Multi-Codec PRB Unpacker
                // -------------------------------------------------------------
                ST_UP_B2: begin
                    if (s_fire) begin
                        up_start_prb <= {up_start_prb_hi, s_axis_tdata[7:0]};
                        up_num_prb   <= (s_axis_tdata[15:8] == 8'd0) ? cfg_carrier_prbs : {1'b0, s_axis_tdata[15:8]};
                        up_comp_m    <= s_axis_tdata[19:16];
                        up_iq_w      <= (s_axis_tdata[23:20] == 4'd0) ? 5'd16 : {1'b0, s_axis_tdata[23:20]};
                        up_beat_buf  <= s_axis_tdata;
                        up_byte_ptr  <= 4'd4; // Byte 36 (`up[10]`) is first PRB byte!
                        up_beat_last <= s_axis_tlast;

                        prb_idx      <= 9'd0;
                        prb_byte_idx <= 6'd0;
                        re_idx       <= 4'd0;
                        comp_idx     <= 5'd0;
                        unc_phase    <= 1'b0;
                        bit_acc      <= 32'd0;
                        bit_cnt      <= 6'd0;
                        state        <= ST_UP_UNPACK;
                    end
                end

                ST_UP_UNPACK: begin
                    // 1-Byte/Clock Multi-Codec PRB Unpacker (`UNC16`, `BFP14`, `BFP9`, `MuLaw8`, `AI-FH4`)
                    if (up_comp_m == 4'h0) begin
                        // Uncompressed 16-bit Big-Endian (`48` bytes/PRB)
                        if (!unc_phase) begin
                            unc_hi    <= cur_byte;
                            unc_phase <= 1'b1;
                        end else begin
                            unc_phase <= 1'b0;
                            if (!comp_idx[0]) begin
                                re_hold_s16 <= $signed({unc_hi, cur_byte});
                                comp_idx    <= comp_idx + 5'd1;
                            end else begin
                                grid_we    <= (dst_prb_w < {2'b00, cfg_carrier_prbs});
                                grid_addr  <= cur_fft_bin;
                                grid_wdata <= {$signed({unc_hi, cur_byte}), re_hold_s16};
                                if (comp_idx == 5'd23) begin
                                    comp_idx <= 5'd0;
                                    re_idx   <= 4'd0;
                                    prb_idx  <= prb_idx + 9'd1;
                                end else begin
                                    comp_idx <= comp_idx + 5'd1;
                                    re_idx   <= re_idx + 4'd1;
                                end
                            end
                        end
                    end else if (up_comp_m == 4'hF) begin
                        // 4-Bit Learned `AI-FH4` (`13` bytes/PRB: 1 exp byte + 12 RE bytes)
                        if (prb_byte_idx == 6'd0) begin
                            prb_exp_u8   <= cur_byte;
                            prb_sc18     <= aifh4_scale_lut(cur_byte);
                            prb_byte_idx <= 6'd1;
                            re_idx       <= 4'd0;
                        end else begin
                            aifh4_prod_r = $signed(aifh4_spline_lut(cur_byte[7:4])) * $signed({1'b0, prb_sc18});
                            aifh4_prod_i = $signed(aifh4_spline_lut(cur_byte[3:0])) * $signed({1'b0, prb_sc18});
                            aifh4_re_s16 = sat16_s32($signed((aifh4_prod_r + 35'sd32768) >>> 16));
                            aifh4_im_s16 = sat16_s32($signed((aifh4_prod_i + 35'sd32768) >>> 16));
                            grid_we      <= (dst_prb_w < {2'b00, cfg_carrier_prbs});
                            grid_addr    <= cur_fft_bin;
                            grid_wdata   <= {aifh4_im_s16, aifh4_re_s16};
                            if (prb_byte_idx == 6'd12) begin
                                prb_byte_idx <= 6'd0;
                                re_idx       <= 4'd0;
                                prb_idx      <= prb_idx + 9'd1;
                            end else begin
                                prb_byte_idx <= prb_byte_idx + 6'd1;
                                re_idx       <= re_idx + 4'd1;
                            end
                        end
                    end else if (up_comp_m == 4'h3) begin
                        // 8-Bit O-RAN WG4 `MuLaw8` (`udCompMeth=0x3`, `25` bytes/PRB: 1B `{compBitWidth,compShift}` + 24 I/Q bytes)
                        if (prb_byte_idx == 6'd0) begin
                            prb_exp_u8   <= cur_byte;
                            prb_byte_idx <= 6'd1;
                            re_idx       <= 4'd0;
                        end else begin
                            mulaw_s16 = decode_mulaw8_q13(cur_byte, prb_exp_u8[3:0]);
                            if (prb_byte_idx[0]) begin
                                re_hold_s16  <= mulaw_s16;
                                prb_byte_idx <= prb_byte_idx + 6'd1;
                            end else begin
                                grid_we    <= (dst_prb_w < {2'b00, cfg_carrier_prbs});
                                grid_addr  <= cur_fft_bin;
                                grid_wdata <= {mulaw_s16, re_hold_s16};
                                if (prb_byte_idx == 6'd24) begin
                                    prb_byte_idx <= 6'd0;
                                    re_idx       <= 4'd0;
                                    prb_idx      <= prb_idx + 9'd1;
                                end else begin
                                    prb_byte_idx <= prb_byte_idx + 6'd1;
                                    re_idx       <= re_idx + 4'd1;
                                end
                            end
                        end
                    end else begin
                        // Standard O-RAN BFP (`BFP9` = 28 B/PRB, `BFP14` = 43 B/PRB)
                        prb_target_bytes = (up_iq_w == 5'd14) ? 6'd42 : 6'd27;
                        if (prb_byte_idx == 6'd0) begin
                            prb_exp_u8   <= cur_byte;
                            prb_byte_idx <= 6'd1;
                            bit_acc      <= 32'd0;
                            bit_cnt      <= 6'd0;
                            comp_idx     <= 5'd0;
                            re_idx       <= 4'd0;
                        end else begin
                            bfp_new_acc = {bit_acc[23:0], cur_byte};
                            bfp_new_cnt = bit_cnt + 6'd8;
                            if (bfp_new_cnt >= {1'b0, up_iq_w}) begin
                                bfp_rem  = bfp_new_cnt - {1'b0, up_iq_w};
                                bfp_mask = (16'h0001 << up_iq_w) - 16'h0001;
                                bfp_u    = (bfp_new_acc >> bfp_rem) & bfp_mask;
                                if (up_iq_w == 5'd14)
                                    bfp_sext = $signed({{2{bfp_u[13]}}, bfp_u[13:0]});
                                else
                                    bfp_sext = $signed({{7{bfp_u[8]}}, bfp_u[8:0]});
                                bfp_shifted = $signed(bfp_sext) <<< prb_exp_u8[3:0];
                                bfp_val_s16 = sat16_s32(bfp_shifted);
                                if (!comp_idx[0]) begin
                                    re_hold_s16 <= bfp_val_s16;
                                end else begin
                                    grid_we    <= (dst_prb_w < {2'b00, cfg_carrier_prbs});
                                    grid_addr  <= cur_fft_bin;
                                    grid_wdata <= {bfp_val_s16, re_hold_s16};
                                    re_idx     <= re_idx + 4'd1;
                                end
                                comp_idx <= comp_idx + 5'd1;
                                bit_cnt  <= bfp_rem;
                            end else begin
                                bit_cnt <= bfp_new_cnt;
                            end
                            bit_acc <= bfp_new_acc;
                            if (prb_byte_idx == prb_target_bytes) begin
                                prb_byte_idx <= 6'd0;
                                comp_idx     <= 5'd0;
                                re_idx       <= 4'd0;
                                prb_idx      <= prb_idx + 9'd1;
                            end else begin
                                prb_byte_idx <= prb_byte_idx + 6'd1;
                            end
                        end
                    end

                    // Check if last PRB of this fragment just finished on this byte!
                    if (
                        ((up_comp_m == 4'h0) && unc_phase && (comp_idx == 5'd23) && ((prb_idx + 9'd1) >= up_num_prb)) ||
                        ((up_comp_m == 4'hF) && (prb_byte_idx == 6'd12) && ((prb_idx + 9'd1) >= up_num_prb)) ||
                        ((up_comp_m == 4'h4) && (prb_byte_idx == 6'd24) && ((prb_idx + 9'd1) >= up_num_prb)) ||
                        ((up_comp_m == 4'h1) && (prb_byte_idx == ((up_iq_w == 5'd14) ? 6'd42 : 6'd27)) && ((prb_idx + 9'd1) >= up_num_prb))
                    ) begin
                        if (up_beat_last) begin
                            state <= up_ebit ? ST_DL_GRANT_RD1 : ST_IDLE;
                        end else begin
                            state <= ST_UP_DRAIN_PAD;
                        end
                    end else if (up_byte_ptr == 4'd15) begin
                        if (up_beat_last) begin
                            state <= up_ebit ? ST_DL_GRANT_RD1 : ST_IDLE;
                        end else begin
                            state <= ST_UP_NEXT_BEAT;
                        end
                    end else begin
                        up_byte_ptr <= up_byte_ptr + 4'd1;
                    end
                end

                ST_UP_NEXT_BEAT: begin
                    if (s_fire) begin
                        up_beat_buf  <= s_axis_tdata;
                        up_byte_ptr  <= 4'd0;
                        up_beat_last <= s_axis_tlast;
                        state        <= ST_UP_UNPACK;
                    end
                end

                ST_UP_DRAIN_PAD: begin
                    if (s_fire && s_axis_tlast) begin
                        state <= up_ebit ? ST_DL_GRANT_RD1 : ST_IDLE;
                    end
                end

                // -------------------------------------------------------------
                // DL Symbol Grant Check -> Hardware Mute OR `4096-IFFT` (+ DPD)
                // -------------------------------------------------------------
                ST_DL_GRANT_RD1: begin
                    grant_raddr <= {up_slot[2:0], up_sym[3:0]};
                    state       <= ST_DL_GRANT_RD2;
                end

                ST_DL_GRANT_RD2: begin
                    // Wait 1 clock for `grant_rdata` synchronous BRAM output
                    state <= ST_DL_CFG_IFFT;
                end

                ST_DL_CFG_IFFT: begin
                    // Evaluate hardware TX safety & DLM gate:
                    // grant_rdata[63]=valid, [62:59]=epoch, [58:56]=sec_type (must be 1), [55]=ul_dir (must be 0)
                    if (
                        (!grant_rdata[63]) ||
                        (grant_rdata[62:59] != cfg_mplane_epoch) ||
                        (grant_rdata[58:56] != 3'd1) ||
                        (grant_rdata[55]) ||
                        sym_any_frag_bad ||
                        (!cfg_tx_array_en) ||
                        (!cfg_tdd_dl_slot_en) ||
                        (cfg_require_splane_lock && (!splane_radio_time_valid))
                    ) begin
                        pm_muted_late_symbols <= pm_muted_late_symbols + 32'd1;
                        tdd_tx_active_pin     <= 1'b0;
                        clr_cnt               <= 13'd0;
                        state                 <= ST_DL_MUTE_OUT;
                    end else begin
                        pm_tx_symbols         <= pm_tx_symbols + 32'd1;
                        tdd_tx_active_pin     <= 1'b1;
                        bfw_use_re            <= ext11_bfw_valid ? ext11_bfw_re_s16 : 16'sd8192;
                        bfw_use_im            <= ext11_bfw_valid ? ext11_bfw_im_s16 : 16'sd0;

                        // Configure `xfft:9.1` for 4096-IFFT (`FWD_INV = 0`, `SCALE_SCH = cfg_fft_scale_sch`)
                        m_axis_fft_cfg_tdata  <= {3'b000, cfg_fft_scale_sch, 1'b0};
                        m_axis_fft_cfg_tvalid <= 1'b1;

                        wg4_use_dut           <= (!cfg_bypass_dpd);
                        wg4_dut_dir_ul        <= 1'b0;

                        fft_collect_active    <= 1'b1;
                        fft_collect_is_ul     <= 1'b0;
                        fft_collect_use_dpd   <= (!cfg_bypass_dpd);
                        fft_collect_prach_en  <= 1'b0;
                        fft_out_bin_cnt       <= 12'd0;
                        dpd_post_drain_cnt    <= 4'd0;
                        fft_out_done_sticky   <= 1'b0;

                        fft_rd_idx            <= 13'd0;
                        fft_rd_v1             <= 1'b0;
                        fft_rd_v2             <= 1'b0;
                        m_axis_fft_in_tvalid  <= 1'b0;
                        state                 <= ST_DL_FEED_IFFT;
                    end
                end

                ST_DL_MUTE_OUT: begin
                    // Clear 4096-subcarrier BRAM & emit 4,096 exact zero DAC samples!
                    if (!out_fifo_almost_full) begin
                        grid_we          <= 1'b1;
                        grid_addr        <= clr_cnt[11:0];
                        grid_wdata       <= 32'd0;
                        wg4_sample_valid <= 1'b1;
                        wg4_sample_re    <= 16'sd0;
                        wg4_sample_im    <= 16'sd0;
                        if (clr_cnt == 13'd4095) begin
                            clr_cnt <= 13'd0;
                            state   <= ST_IDLE;
                        end else begin
                            clr_cnt <= clr_cnt + 13'd1;
                        end
                    end
                end

                ST_DL_FEED_IFFT: begin
                    if (fft_pipe_adv) begin
                        // Stage 3 -> `m_axis_fft_in`
                        m_axis_fft_in_tvalid <= fft_rd_v2;
                        m_axis_fft_in_tlast  <= fft_rd_last2;
                        m_axis_fft_in_tdata  <= {fft_mul_im, fft_mul_re};

                        // Stage 2: Complex Beamforming Multiply (Q2.13)
                        fft_rd_v2    <= fft_rd_v1;
                        fft_rd_last2 <= fft_rd_last1;
                        fft_mul_re   <= sat16_s32($signed((bm_re_p + 33'sd4096) >>> 13));
                        fft_mul_im   <= sat16_s32($signed((bm_im_p + 33'sd4096) >>> 13));

                        // Stage 1: `READ_FIRST` Clear-on-Read from `re_grid_bram[0..4095]` via `mux_grid_*`
                        if (fft_rd_idx < 13'd4096) begin
                            fft_rd_v1    <= 1'b1;
                            fft_rd_last1 <= (fft_rd_idx == 13'd4095);
                            fft_rd_idx   <= fft_rd_idx + 13'd1;
                        end else begin
                            fft_rd_v1    <= 1'b0;
                            fft_rd_last1 <= 1'b0;
                            if (!fft_rd_v1 && !fft_rd_v2 && !m_axis_fft_in_tvalid) begin
                                state <= ST_DL_WAIT_FFT;
                            end
                        end
                    end
                end

                ST_DL_WAIT_FFT: begin
                    if (fft_out_done_sticky) begin
                        fft_out_done_sticky <= 1'b0;
                        tdd_tx_active_pin   <= 1'b0;
                        wg4_use_dut         <= 1'b0;
                        state               <= ST_IDLE;
                    end
                end

                // -------------------------------------------------------------
                // UL Time-Domain Low-PHY -> (I/Q Whitener) -> `4096-FFT` + PRACH
                // -------------------------------------------------------------
                ST_UL_GRANT_RD1: begin
                    grant_raddr <= {ul_slot_r[2:0], ul_sym_r[3:0]};
                    state       <= ST_UL_GRANT_RD2;
                end

                ST_UL_GRANT_RD2: begin
                    state <= ST_UL_CFG_FFT;
                end

                ST_UL_CFG_FFT: begin
                    pm_tx_symbols         <= pm_tx_symbols + 32'd1;
                    m_axis_fft_cfg_tdata  <= {3'b000, cfg_fft_scale_sch, 1'b1}; // Forward 4096-FFT!
                    m_axis_fft_cfg_tvalid <= 1'b1;

                    wg4_use_dut           <= cfg_ul_iq_whiten_en;
                    wg4_dut_dir_ul        <= 1'b1;

                    fft_collect_active    <= 1'b1;
                    fft_collect_is_ul     <= 1'b1;
                    fft_collect_use_dpd   <= 1'b0;
                    fft_collect_prach_en  <= grant_rdata[63] && (grant_rdata[58:56] == 3'd3);
                    fft_collect_prach_sc0 <= grant_rdata[11:0];
                    if (grant_rdata[63] && (grant_rdata[58:56] == 3'd3)) begin
                        prach_subband_energy <= 32'd0;
                        prach_peak_pwr       <= 20'd0;
                        prach_peak_bin       <= 12'd0;
                    end
                    fft_out_bin_cnt       <= 12'd0;
                    fft_out_done_sticky   <= 1'b0;

                    ul_unp_rem            <= 2'd0;
                    ul_beat_cnt           <= 11'd0;
                    ul_fft_sent_cnt       <= 13'd0;
                    ul_dut_drain_cnt      <= 4'd0;
                    ul_skid_wptr          <= 5'd0;
                    ul_skid_rptr          <= 5'd0;
                    ul_skid_cnt           <= 6'd0;
                    m_axis_fft_in_tvalid  <= 1'b0;
                    state                 <= ST_UL_FEED_FFT;
                end

                ST_UL_FEED_FFT: begin
                    if (!cfg_ul_iq_whiten_en) begin
                        // Direct 4-sample/beat unpacker -> `m_axis_fft_in`
                        if (fft_pipe_adv) begin
                            if (ul_unp_rem == 2'd3) begin
                                m_axis_fft_in_tvalid <= 1'b1;
                                m_axis_fft_in_tdata  <= {ul_p1_i, ul_p1_r};
                                m_axis_fft_in_tlast  <= 1'b0;
                                ul_unp_rem           <= 2'd2;
                                ul_fft_sent_cnt      <= ul_fft_sent_cnt + 13'd1;
                            end else if (ul_unp_rem == 2'd2) begin
                                m_axis_fft_in_tvalid <= 1'b1;
                                m_axis_fft_in_tdata  <= {ul_p2_i, ul_p2_r};
                                m_axis_fft_in_tlast  <= 1'b0;
                                ul_unp_rem           <= 2'd1;
                                ul_fft_sent_cnt      <= ul_fft_sent_cnt + 13'd1;
                            end else if (ul_unp_rem == 2'd1) begin
                                m_axis_fft_in_tvalid <= 1'b1;
                                m_axis_fft_in_tdata  <= {ul_p3_i, ul_p3_r};
                                m_axis_fft_in_tlast  <= (ul_fft_sent_cnt == 13'd4095);
                                ul_unp_rem           <= 2'd0;
                                ul_fft_sent_cnt      <= ul_fft_sent_cnt + 13'd1;
                            end else if (s_fire) begin
                                m_axis_fft_in_tvalid <= 1'b1;
                                m_axis_fft_in_tdata  <= s_axis_tdata[31:0];
                                m_axis_fft_in_tlast  <= 1'b0;
                                ul_p1_r              <= $signed(s_axis_tdata[47:32]);
                                ul_p1_i              <= $signed(s_axis_tdata[63:48]);
                                ul_p2_r              <= $signed(s_axis_tdata[79:64]);
                                ul_p2_i              <= $signed(s_axis_tdata[95:80]);
                                ul_p3_r              <= $signed(s_axis_tdata[111:96]);
                                ul_p3_i              <= $signed(s_axis_tdata[127:112]);
                                ul_unp_rem           <= 2'd3;
                                ul_beat_cnt          <= ul_beat_cnt + 11'd1;
                                ul_fft_sent_cnt      <= ul_fft_sent_cnt + 13'd1;
                            end else begin
                                m_axis_fft_in_tvalid <= 1'b0;
                                m_axis_fft_in_tlast  <= 1'b0;
                                if (ul_fft_sent_cnt >= 13'd4096)
                                    state <= ST_UL_WAIT_FFT;
                            end
                        end
                    end else begin
                        // Unpack -> `AI_ORU_7P2X_DUT` UL I/Q Whitener -> 32-deep Skid FIFO -> `m_axis_fft_in`
                        if (ul_unp_rem == 2'd3) begin
                            wg4_dut_valid_in <= 1'b1;
                            wg4_dut_xr       <= ul_p1_r;
                            wg4_dut_xi       <= ul_p1_i;
                            ul_unp_rem       <= 2'd2;
                        end else if (ul_unp_rem == 2'd2) begin
                            wg4_dut_valid_in <= 1'b1;
                            wg4_dut_xr       <= ul_p2_r;
                            wg4_dut_xi       <= ul_p2_i;
                            ul_unp_rem       <= 2'd1;
                        end else if (ul_unp_rem == 2'd1) begin
                            wg4_dut_valid_in <= 1'b1;
                            wg4_dut_xr       <= ul_p3_r;
                            wg4_dut_xi       <= ul_p3_i;
                            ul_unp_rem       <= 2'd0;
                            if (ul_beat_cnt == 11'd1024)
                                ul_dut_drain_cnt <= 4'd15;
                        end else if (ul_dut_drain_cnt != 4'd0) begin
                            wg4_dut_drain_active <= 1'b1;
                            wg4_dut_xr           <= 16'sd0;
                            wg4_dut_xi           <= 16'sd0;
                            ul_dut_drain_cnt     <= ul_dut_drain_cnt - 4'd1;
                        end else if (s_fire) begin
                            wg4_dut_valid_in <= 1'b1;
                            wg4_dut_xr       <= $signed(s_axis_tdata[15:0]);
                            wg4_dut_xi       <= $signed(s_axis_tdata[31:16]);
                            ul_p1_r          <= $signed(s_axis_tdata[47:32]);
                            ul_p1_i          <= $signed(s_axis_tdata[63:48]);
                            ul_p2_r          <= $signed(s_axis_tdata[79:64]);
                            ul_p2_i          <= $signed(s_axis_tdata[95:80]);
                            ul_p3_r          <= $signed(s_axis_tdata[111:96]);
                            ul_p3_i          <= $signed(s_axis_tdata[127:112]);
                            ul_unp_rem       <= 2'd3;
                            ul_beat_cnt      <= ul_beat_cnt + 11'd1;
                        end

                        // Skid FIFO push/pop
                        if (dut_valid_out) begin
                            ul_skid_mem[ul_skid_wptr] <= {dut_y_im, dut_y_re};
                            ul_skid_wptr <= ul_skid_wptr + 5'd1;
                        end
                        if (fft_pipe_adv) begin
                            if (ul_skid_cnt != 6'd0) begin
                                m_axis_fft_in_tvalid <= 1'b1;
                                m_axis_fft_in_tdata  <= ul_skid_mem[ul_skid_rptr];
                                m_axis_fft_in_tlast  <= (ul_fft_sent_cnt == 13'd4095);
                                ul_skid_rptr         <= ul_skid_rptr + 5'd1;
                                ul_fft_sent_cnt      <= ul_fft_sent_cnt + 13'd1;
                            end else begin
                                m_axis_fft_in_tvalid <= 1'b0;
                                m_axis_fft_in_tlast  <= 1'b0;
                                if (ul_fft_sent_cnt >= 13'd4096)
                                    state <= ST_UL_WAIT_FFT;
                            end
                        end
                        case ({dut_valid_out, (fft_pipe_adv && (ul_skid_cnt != 6'd0))})
                            2'b10: ul_skid_cnt <= ul_skid_cnt + 6'd1;
                            2'b01: ul_skid_cnt <= ul_skid_cnt - 6'd1;
                            default: ul_skid_cnt <= ul_skid_cnt;
                        endcase
                    end
                end

                ST_UL_WAIT_FFT: begin
                    if (fft_out_done_sticky) begin
                        fft_out_done_sticky <= 1'b0;
                        wg4_use_dut         <= 1'b0;
                        state               <= ST_IDLE;
                    end
                end

                default: state <= ST_IDLE;
            endcase
        end
    end

endmodule
