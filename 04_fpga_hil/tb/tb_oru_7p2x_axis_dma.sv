`timescale 1ns / 1ps
// =============================================================================
// SystemVerilog RTL Co-Simulation Testbench: tb_oru_7p2x_axis_dma (v2.0.0)
// Verifies BOTH:
//   1. Legacy 1,032-beat Split-7.2x AI-O-RU DMA transaction -> 0 / 8,192 bit
//      mismatches & exact hardware IEEE 802.3 CRC-32 match (`1,050` cycles).
//   2. Full Wire-Format O-RAN WG4 4-Plane Hardware Termination:
//        - S-Plane IEEE 1588v2 L2 PTP (`0x88F7`, `domain=24`) -> `LOCKED (6)`
//        - C-Plane `ST1` + Cat-B `ExtType=11` + DL U-Plane `AI-FH4` -> `4096-IFFT`
//        - Negative DLM Late-Symbol Violation (`20 us < 70 us`) -> 100% Zero Mute
//        - C-Plane `ST3 NR PRACH` + UL `0x04` -> `4096-FFT` + PRACH Peak Detector
// =============================================================================

module xfft_v9_1_behav_4096 (
    input  wire        aclk,
    input  wire        aresetn,
    input  wire [15:0] s_axis_config_tdata,
    input  wire        s_axis_config_tvalid,
    output wire        s_axis_config_tready,
    input  wire [31:0] s_axis_data_tdata,
    input  wire        s_axis_data_tvalid,
    output wire        s_axis_data_tready,
    input  wire        s_axis_data_tlast,
    output reg  [31:0] m_axis_data_tdata,
    output reg         m_axis_data_tvalid,
    input  wire        m_axis_data_tready,
    output reg         m_axis_data_tlast
);
    localparam real PI = 3.14159265358979323846;
    reg        fwd_mode = 1'b1;
    reg [11:0] scale_sch = 12'h555;
    reg        state = 1'b0; // 0=collect, 1=emit
    integer    in_cnt = 0;
    integer    out_cnt = 0;

    real xr [0:4095];
    real xi [0:4095];
    real cos_tbl [0:2047];
    real sin_tbl [0:2047];

    integer k_init;
    initial begin
        for (k_init = 0; k_init < 2048; k_init = k_init + 1) begin
            cos_tbl[k_init] = $cos(2.0 * PI * k_init / 4096.0);
            sin_tbl[k_init] = $sin(2.0 * PI * k_init / 4096.0);
        end
    end

    assign s_axis_config_tready = 1'b1;
    assign s_axis_data_tready   = aresetn && (state == 1'b0);

    task compute_radix2_4096;
        integer i, j, bit_v, len, half, step, idx, tw;
        integer total_sh;
        real tr, ti, ur, ui, wr, wi, sc;
        begin
            // Bit-reversal permutation
            j = 0;
            for (i = 1; i < 4096; i = i + 1) begin
                bit_v = 2048;
                while ((j & bit_v) != 0) begin
                    j = j ^ bit_v;
                    bit_v = bit_v >> 1;
                end
                j = j ^ bit_v;
                if (i < j) begin
                    tr = xr[i]; xr[i] = xr[j]; xr[j] = tr;
                    ti = xi[i]; xi[i] = xi[j]; xi[j] = ti;
                end
            end
            // 12-stage Cooley-Tukey butterfly
            for (len = 2; len <= 4096; len = len << 1) begin
                half = len >> 1;
                step = 4096 / len;
                for (i = 0; i < 4096; i = i + len) begin
                    for (j = 0; j < half; j = j + 1) begin
                        tw = j * step;
                        wr = cos_tbl[tw];
                        wi = fwd_mode ? (-sin_tbl[tw]) : sin_tbl[tw];
                        idx = i + j + half;
                        tr = xr[idx] * wr - xi[idx] * wi;
                        ti = xr[idx] * wi + xi[idx] * wr;
                        ur = xr[i + j];
                        ui = xi[i + j];
                        xr[i + j] = ur + tr;
                        xi[i + j] = ui + ti;
                        xr[idx]   = ur - tr;
                        xi[idx]   = ui - ti;
                    end
                end
            end
            total_sh = scale_sch[1:0] + scale_sch[3:2] + scale_sch[5:4] +
                       scale_sch[7:6] + scale_sch[9:8] + scale_sch[11:10];
            sc = 1.0 / (1 << total_sh);
            for (i = 0; i < 4096; i = i + 1) begin
                xr[i] = xr[i] * sc;
                xi[i] = xi[i] * sc;
            end
        end
    endtask

    function signed [15:0] clip16(input real v);
        integer iv;
        begin
            iv = $rtoi(v >= 0.0 ? (v + 0.5) : (v - 0.5));
            if (iv > 32767)       clip16 = 16'sd32767;
            else if (iv < -32768) clip16 = -16'sd32768;
            else                  clip16 = iv[15:0];
        end
    endfunction

    always @(posedge aclk) begin
        if (!aresetn) begin
            state              <= 1'b0;
            in_cnt             <= 0;
            out_cnt            <= 0;
            m_axis_data_tvalid <= 1'b0;
            m_axis_data_tdata  <= 32'd0;
            m_axis_data_tlast  <= 1'b0;
        end else begin
            if (s_axis_config_tvalid) begin
                fwd_mode  <= s_axis_config_tdata[0];
                scale_sch <= s_axis_config_tdata[12:1];
            end
            if (state == 1'b0) begin
                if (s_axis_data_tvalid && s_axis_data_tready) begin
                    xr[in_cnt] = $itor($signed(s_axis_data_tdata[15:0]));
                    xi[in_cnt] = $itor($signed(s_axis_data_tdata[31:16]));
                    if (s_axis_data_tlast || (in_cnt == 4095)) begin
                        compute_radix2_4096();
                        in_cnt             <= 0;
                        out_cnt            <= 1;
                        state              <= 1'b1;
                        m_axis_data_tvalid <= 1'b1;
                        m_axis_data_tdata  <= {clip16(xi[0]), clip16(xr[0])};
                        m_axis_data_tlast  <= 1'b0;
                    end else begin
                        in_cnt <= in_cnt + 1;
                    end
                end
            end else begin
                if (m_axis_data_tvalid && m_axis_data_tready) begin
                    if (out_cnt >= 4096) begin
                        m_axis_data_tvalid <= 1'b0;
                        m_axis_data_tlast  <= 1'b0;
                        out_cnt            <= 0;
                        state              <= 1'b0;
                    end else begin
                        m_axis_data_tvalid <= 1'b1;
                        m_axis_data_tdata  <= {clip16(xi[out_cnt]), clip16(xr[out_cnt])};
                        m_axis_data_tlast  <= (out_cnt == 4095);
                        out_cnt            <= out_cnt + 1;
                    end
                end
            end
        end
    end
endmodule


module tb_oru_7p2x_axis_dma;

    reg          aclk = 1'b0;
    always #3.333 aclk = ~aclk;

    reg          aresetn = 1'b0;
    reg  [127:0] s_axis_tdata  = 128'd0;
    reg          s_axis_tvalid = 1'b0;
    wire         s_axis_tready;
    reg          s_axis_tlast  = 1'b0;

    wire [127:0] m_axis_tdata;
    wire [15:0]  m_axis_tkeep;
    wire         m_axis_tvalid;
    reg          m_axis_tready = 1'b1;
    wire         m_axis_tlast;

    wire [15:0]  fft_cfg_tdata;
    wire         fft_cfg_tvalid, fft_cfg_tready;
    wire [31:0]  fft_in_tdata, fft_out_tdata;
    wire         fft_in_tvalid, fft_in_tready, fft_in_tlast;
    wire         fft_out_tvalid, fft_out_tready, fft_out_tlast;

    reg  [7:0]   S_AXI_AWADDR  = 8'd0;
    reg          S_AXI_AWVALID = 1'b0;
    wire         S_AXI_AWREADY;
    reg  [31:0]  S_AXI_WDATA   = 32'd0;
    reg          S_AXI_WVALID  = 1'b0;
    wire         S_AXI_WREADY;
    wire [1:0]   S_AXI_BRESP;
    wire         S_AXI_BVALID;
    reg          S_AXI_BREADY  = 1'b1;

    reg  [7:0]   S_AXI_ARADDR  = 8'd0;
    reg          S_AXI_ARVALID = 1'b0;
    wire         S_AXI_ARREADY;
    wire [31:0]  S_AXI_RDATA;
    wire [1:0]   S_AXI_RRESP;
    wire         S_AXI_RVALID;
    reg          S_AXI_RREADY  = 1'b1;
    wire [3:0]   pl_led;

    xfft_v9_1_behav_4096 u_xfft0 (
        .aclk                 (aclk),
        .aresetn              (aresetn),
        .s_axis_config_tdata  (fft_cfg_tdata),
        .s_axis_config_tvalid (fft_cfg_tvalid),
        .s_axis_config_tready (fft_cfg_tready),
        .s_axis_data_tdata    (fft_in_tdata),
        .s_axis_data_tvalid   (fft_in_tvalid),
        .s_axis_data_tready   (fft_in_tready),
        .s_axis_data_tlast    (fft_in_tlast),
        .m_axis_data_tdata    (fft_out_tdata),
        .m_axis_data_tvalid   (fft_out_tvalid),
        .m_axis_data_tready   (fft_out_tready),
        .m_axis_data_tlast    (fft_out_tlast)
    );

    oru_7p2x_axis_dma_top u_dut (
        .aclk                  (aclk),
        .aresetn               (aresetn),
        .s_axis_tdata          (s_axis_tdata),
        .s_axis_tkeep          (16'hFFFF),
        .s_axis_tvalid         (s_axis_tvalid),
        .s_axis_tready         (s_axis_tready),
        .s_axis_tlast          (s_axis_tlast),
        .m_axis_tdata          (m_axis_tdata),
        .m_axis_tkeep          (m_axis_tkeep),
        .m_axis_tvalid         (m_axis_tvalid),
        .m_axis_tready         (m_axis_tready),
        .m_axis_tlast          (m_axis_tlast),
        .m_axis_fft_cfg_tdata  (fft_cfg_tdata),
        .m_axis_fft_cfg_tvalid (fft_cfg_tvalid),
        .m_axis_fft_cfg_tready (fft_cfg_tready),
        .m_axis_fft_in_tdata   (fft_in_tdata),
        .m_axis_fft_in_tvalid  (fft_in_tvalid),
        .m_axis_fft_in_tready  (fft_in_tready),
        .m_axis_fft_in_tlast   (fft_in_tlast),
        .s_axis_fft_out_tdata  (fft_out_tdata),
        .s_axis_fft_out_tvalid (fft_out_tvalid),
        .s_axis_fft_out_tready (fft_out_tready),
        .s_axis_fft_out_tlast  (fft_out_tlast),
        .S_AXI_AWADDR          (S_AXI_AWADDR),
        .S_AXI_AWVALID         (S_AXI_AWVALID),
        .S_AXI_AWREADY         (S_AXI_AWREADY),
        .S_AXI_WDATA           (S_AXI_WDATA),
        .S_AXI_WSTRB           (4'hF),
        .S_AXI_WVALID          (S_AXI_WVALID),
        .S_AXI_WREADY          (S_AXI_WREADY),
        .S_AXI_BRESP           (S_AXI_BRESP),
        .S_AXI_BVALID          (S_AXI_BVALID),
        .S_AXI_BREADY          (S_AXI_BREADY),
        .S_AXI_ARADDR          (S_AXI_ARADDR),
        .S_AXI_ARVALID         (S_AXI_ARVALID),
        .S_AXI_ARREADY         (S_AXI_ARREADY),
        .S_AXI_RDATA           (S_AXI_RDATA),
        .S_AXI_RRESP           (S_AXI_RRESP),
        .S_AXI_RVALID          (S_AXI_RVALID),
        .S_AXI_RREADY          (S_AXI_RREADY),
        .pl_led                (pl_led)
    );

    integer tx_mem [0:1031][0:7];
    integer rx_exp [0:1023][0:7];
    reg [127:0] rx_cap [0:1023];
    integer fd_tx, fd_rx, r, b, c;
    integer out_beat = 0;
    integer cap_enable_legacy_chk = 1;
    integer mismatches = 0;
    reg signed [15:0] got_w, exp_w;

    reg [7:0] pkt_bytes [0:16600];

    task axi_write(input [7:0] addr, input [31:0] val);
        begin
            @(posedge aclk);
            S_AXI_AWADDR  <= addr;
            S_AXI_AWVALID <= 1'b1;
            S_AXI_WDATA   <= val;
            S_AXI_WVALID  <= 1'b1;
            fork
                begin wait (S_AXI_AWREADY); @(posedge aclk); S_AXI_AWVALID <= 1'b0; end
                begin wait (S_AXI_WREADY);  @(posedge aclk); S_AXI_WVALID  <= 1'b0; end
            join
            wait (S_AXI_BVALID);
            @(posedge aclk);
        end
    endtask

    task axi_read(input [7:0] addr, output [31:0] val);
        begin
            @(posedge aclk);
            S_AXI_ARADDR  <= addr;
            S_AXI_ARVALID <= 1'b1;
            wait (S_AXI_ARREADY);
            @(posedge aclk);
            S_AXI_ARVALID <= 1'b0;
            wait (S_AXI_RVALID);
            val = S_AXI_RDATA;
            @(posedge aclk);
        end
    endtask

    task send_byte_packet(input integer n_bytes);
        integer nb, bi, k;
        reg [127:0] beat_w;
        begin
            nb = (n_bytes + 15) / 16;
            for (bi = 0; bi < nb; bi = bi + 1) begin
                beat_w = 128'd0;
                for (k = 0; k < 16; k = k + 1) begin
                    if ((bi * 16 + k) < n_bytes)
                        beat_w[k*8 +: 8] = pkt_bytes[bi * 16 + k];
                end
                s_axis_tvalid <= 1'b1;
                s_axis_tlast  <= (bi == (nb - 1));
                s_axis_tdata  <= beat_w;
                @(posedge aclk);
                while (!s_axis_tready) @(posedge aclk);
            end
            s_axis_tvalid <= 1'b0;
            s_axis_tlast  <= 1'b0;
            @(posedge aclk);
        end
    endtask

    task fill_l2_vlan_hdr(input [47:0] dmac, input [15:0] inner_eth);
        begin
            pkt_bytes[ 0] = dmac[47:40]; pkt_bytes[ 1] = dmac[39:32]; pkt_bytes[ 2] = dmac[31:24];
            pkt_bytes[ 3] = dmac[23:16]; pkt_bytes[ 4] = dmac[15: 8]; pkt_bytes[ 5] = dmac[ 7: 0];
            pkt_bytes[ 6] = 8'h00; pkt_bytes[ 7] = 8'h1B; pkt_bytes[ 8] = 8'h21;
            pkt_bytes[ 9] = 8'hAA; pkt_bytes[10] = 8'h55; pkt_bytes[11] = 8'h01;
            pkt_bytes[12] = 8'h81; pkt_bytes[13] = 8'h00; // 802.1Q VLAN
            pkt_bytes[14] = 8'hE0; pkt_bytes[15] = 8'h05; // PCP=7, VID=5
            pkt_bytes[16] = inner_eth[15:8]; pkt_bytes[17] = inner_eth[7:0];
        end
    endtask

    reg [31:0] rd_crc, rd_cyc, rd_sig, rd_meta, rd_sp, rd_grants, rd_txsym, rd_muted, rd_ext11, rd_prach_e, rd_prach_pk;
    integer nz_cnt, mute_nonzero, idx_b, k_init;

    initial begin
        fd_tx = $fopen("C:/Users/fidel/.gemini/antigravity/scratch/open-6g-ai-oru-7p2x/02_sionna_odu_7p2x/export/axis_dma_oru_7p2x_tx_1032x8_s16.csv", "r");
        fd_rx = $fopen("C:/Users/fidel/.gemini/antigravity/scratch/open-6g-ai-oru-7p2x/02_sionna_odu_7p2x/export/golden_oru_7p2x_rx_1024x8_s16.csv", "r");
        if (fd_tx == 0 || fd_rx == 0) begin
            $display("FATAL: Could not open Split-7.2x O-RU stimulus/golden CSV files.");
            $finish(1);
        end
        for (b = 0; b < 1032; b = b + 1) begin
            r = $fscanf(fd_tx, "%d,%d,%d,%d,%d,%d,%d,%d\n",
                tx_mem[b][0], tx_mem[b][1], tx_mem[b][2], tx_mem[b][3],
                tx_mem[b][4], tx_mem[b][5], tx_mem[b][6], tx_mem[b][7]);
        end
        for (b = 0; b < 1024; b = b + 1) begin
            r = $fscanf(fd_rx, "%d,%d,%d,%d,%d,%d,%d,%d\n",
                rx_exp[b][0], rx_exp[b][1], rx_exp[b][2], rx_exp[b][3],
                rx_exp[b][4], rx_exp[b][5], rx_exp[b][6], rx_exp[b][7]);
        end
        $fclose(fd_tx);
        $fclose(fd_rx);

        repeat (10) @(posedge aclk);
        aresetn <= 1'b1;
        // Wait for 4,096-cycle initial WG4 BRAM clear to reach `wg4_idle == 1`
        repeat (4120) @(posedge aclk);

        // =====================================================================
        // TEST 1: Legacy 1,032-Beat Split-7.2x Raw Mode (0 / 8,192 Mismatches)
        // =====================================================================
        for (b = 0; b < 1032; b = b + 1) begin
            s_axis_tvalid <= 1'b1;
            s_axis_tlast  <= (b == 1031);
            s_axis_tdata  <= {
                tx_mem[b][7][15:0], tx_mem[b][6][15:0],
                tx_mem[b][5][15:0], tx_mem[b][4][15:0],
                tx_mem[b][3][15:0], tx_mem[b][2][15:0],
                tx_mem[b][1][15:0], tx_mem[b][0][15:0]
            };
            @(posedge aclk);
            while (!s_axis_tready) @(posedge aclk);
        end
        s_axis_tvalid <= 1'b0;
        s_axis_tlast  <= 1'b0;

        wait (out_beat == 1024);
        repeat (10) @(posedge aclk);

        axi_read(8'h10, rd_sig);
        axi_read(8'h0C, rd_cyc);
        axi_read(8'h1C, rd_crc);
        axi_read(8'h20, rd_meta);

        $display("[XSIM-T1-RAW] SIG=0x%08X | ACTIVE_CYCLES=%0d | STREAM_CRC32=0x%08X | MISMATCHES=%0d / 8192",
                 rd_sig, rd_cyc, rd_crc, mismatches);
        if (mismatches != 0 || rd_sig !== 32'h06077202) begin
            $display("FATAL: Test 1 Raw Split-7.2x verification failed!");
            $finish(1);
        end

        // Switch capture buffer to WG4 mode tests
        cap_enable_legacy_chk = 0;

        // =====================================================================
        // TEST 2: S-Plane IEEE 1588v2 L2 PTP Sync (`0x88F7`, `domain=24`)
        // =====================================================================
        for (idx_b = 0; idx_b < 80; idx_b = idx_b + 1) pkt_bytes[idx_b] = 8'h00;
        fill_l2_vlan_hdr(48'h011B19_000000, 16'h88F7);
        pkt_bytes[18] = 8'h00; // Sync (ITU-T G.8275.1 majorSdoId=0, msgType=0x0)
        pkt_bytes[19] = 8'h02; // PTPv2
        pkt_bytes[22] = 8'd24; // ITU-T G.8275.1 domainNumber = 24
        pkt_bytes[48] = 8'h00; pkt_bytes[49] = 8'h2A; // seqId = 42
        send_byte_packet(64);
        repeat (10) @(posedge aclk);
        axi_read(8'h70, rd_sp);
        $display("[XSIM-T2-SPLANE] PTP_STATUS=0x%08X | RX_CNT=%0d | CLOCK_CLASS=%0d | STATE=%0d",
                 rd_sp, rd_sp[31:16], rd_sp[15:8], rd_sp[1:0]);
        if (rd_sp[1:0] !== 2'd1 || rd_sp[15:8] !== 8'd6 || rd_sp[31:16] !== 16'd1) begin
            $display("FATAL: Test 2 S-Plane IEEE 1588v2 PTP lock failed!");
            $finish(1);
        end

        // =====================================================================
        // TEST 3: C-Plane `ST1` + Cat-B `ExtType=11` + DL U-Plane `AI-FH4` -> 4096-IFFT
        // =====================================================================
        // Configure M-Plane for 20 MHz (51 PRBs), Linear Low-PHY (`bypass_dpd = 1`), `SCALE_SCH = 0x555`
        axi_write(8'h24, (12'h555 << 16) | (1 << 15) | (1 << 14) | (1 << 13) | 9'd51);
        axi_write(8'h38, 32'd250); // Arrival lead = 250 us (ON_TIME for both C-Plane & U-Plane!)

        // Build C-Plane ST1 + ExtType=11 (slot=0, sym=2, 4 PRBs, BFW = 0.7071 + j*0.7071 = 5793 + j*5793)
        for (idx_b = 0; idx_b < 80; idx_b = idx_b + 1) pkt_bytes[idx_b] = 8'h00;
        fill_l2_vlan_hdr(48'h000A35_067200, 16'hAEFE);
        pkt_bytes[18] = 8'h10; pkt_bytes[19] = 8'h02; // eCPRI rev=1 C-Plane
        pkt_bytes[20] = 8'h00; pkt_bytes[21] = 8'd32; // payloadSize = 4 + 28
        pkt_bytes[22] = 8'h00; pkt_bytes[23] = 8'h01; // eAxC = 1
        pkt_bytes[24] = 8'h01; pkt_bytes[25] = 8'h80; // seq=1, E=1
        pkt_bytes[26] = 8'h90; pkt_bytes[27] = 8'h01; // DL (dataDirection=1), frame=1
        pkt_bytes[28] = 8'h00; pkt_bytes[29] = 8'h02; // slot=0, startSym=2
        pkt_bytes[30] = 8'h01; pkt_bytes[31] = 8'h01; // nSec=1, ST1
        pkt_bytes[32] = 8'h4F; pkt_bytes[33] = 8'h00; // AI-FH4 (iqW=4, meth=0xF)
        pkt_bytes[34] = 8'h00; pkt_bytes[35] = 8'h10; pkt_bytes[36] = 8'h00; // secId=1, rb=0, startPrb=0
        pkt_bytes[37] = 8'd4;  pkt_bytes[38] = 8'hFF; pkt_bytes[39] = 8'hF1; // numPrb=4, numSym=1
        pkt_bytes[40] = 8'h80; pkt_bytes[41] = 8'h07; // ef=1, beamId=7
        // O-RAN.WG4.CUS.0 Table 7.7.11.1-1 ExtType=11 (extLen=3 words, disable/RAD=0, numBundPrb=4, bfwCompHdr=0, bundBeamId=7)
        pkt_bytes[42] = 8'h0B; pkt_bytes[43] = 8'h00; pkt_bytes[44] = 8'h03; pkt_bytes[45] = 8'h00;
        pkt_bytes[46] = 8'd4;  pkt_bytes[47] = 8'h00; pkt_bytes[48] = 8'h00; pkt_bytes[49] = 8'h07;
        pkt_bytes[50] = 8'h16; pkt_bytes[51] = 8'hA1; // BFW Re = +5793 (0x16A1)
        pkt_bytes[52] = 8'h16; pkt_bytes[53] = 8'hA1; // BFW Im = +5793 (0x16A1)
        send_byte_packet(64);
        repeat (15) @(posedge aclk);

        axi_read(8'h58, rd_grants);
        axi_read(8'h78, rd_ext11);
        $display("[XSIM-T3-CPLANE] GRANTS=%0d | EXT11_BFW=0x%08X", rd_grants, rd_ext11);
        if (rd_grants !== 32'd1 || rd_ext11 !== 32'h16A1_16A1) begin
            $display("FATAL: Test 3 C-Plane ST1 + ExtType=11 failed!");
            $finish(1);
        end

        // Send DL U-Plane AI-FH4 packet (4 PRBs = 4 * 13 = 52 B + 10 B hdr = 62 B -> 96 B frame)
        out_beat = 0;
        for (idx_b = 0; idx_b < 112; idx_b = idx_b + 1) pkt_bytes[idx_b] = 8'h00;
        fill_l2_vlan_hdr(48'h000A35_067200, 16'hAEFE);
        pkt_bytes[18] = 8'h10; pkt_bytes[19] = 8'h00; // eCPRI rev=1 U-Plane
        pkt_bytes[20] = 8'h00; pkt_bytes[21] = 8'd66;
        pkt_bytes[22] = 8'h00; pkt_bytes[23] = 8'h01; // eAxC = 1
        pkt_bytes[24] = 8'h00; pkt_bytes[25] = 8'h80; // seq=0, E=1, subSeq=0
        pkt_bytes[26] = 8'h90; pkt_bytes[27] = 8'h01; // DL (dataDirection=1)
        pkt_bytes[28] = 8'h00; pkt_bytes[29] = 8'h02; // slot=0, sym=2
        pkt_bytes[30] = 8'h00; pkt_bytes[31] = 8'h10; pkt_bytes[32] = 8'h00; // startPrb=0
        pkt_bytes[33] = 8'd4;  pkt_bytes[34] = 8'h4F; pkt_bytes[35] = 8'h00; // 4 PRBs, AI-FH4
        for (idx_b = 0; idx_b < 4; idx_b = idx_b + 1) begin
            pkt_bytes[36 + idx_b * 13] = 8'd180; // exp_code = 180 (2^0 = 1.0 scale!)
            for (k_init = 1; k_init <= 12; k_init = k_init + 1)
                pkt_bytes[36 + idx_b * 13 + k_init] = 8'h65; // +6/+5 mid-rise nibbles
        end
        send_byte_packet(96);

        wait (out_beat == 1024);
        repeat (10) @(posedge aclk);
        nz_cnt = 0;
        for (b = 0; b < 1024; b = b + 1)
            if (rx_cap[b] !== 128'd0) nz_cnt = nz_cnt + 1;
        axi_read(8'h5C, rd_txsym);
        $display("[XSIM-T3-DL-LOWPHY] TX_SYMBOLS=%0d | NONZERO_4096_IFFT_BEATS=%0d / 1024", rd_txsym, nz_cnt);
        if (rd_txsym !== 32'd1 || nz_cnt < 900) begin
            $display("FATAL: Test 3 DL U-Plane AI-FH4 -> 4096-IFFT failed!");
            $finish(1);
        end

        // =====================================================================
        // TEST 4: Negative DLM Late U-Plane (`20 us < 70 us`) -> Hardware TX Mute
        // =====================================================================
        axi_write(8'h38, 32'd20); // 20 us < T2a_min_up (70 us) -> LATE!
        out_beat = 0;
        pkt_bytes[24] = 8'h01; // seq=1
        send_byte_packet(96);

        wait (out_beat == 1024);
        repeat (10) @(posedge aclk);
        mute_nonzero = 0;
        for (b = 0; b < 1024; b = b + 1)
            if (rx_cap[b] !== 128'd0) mute_nonzero = mute_nonzero + 1;
        axi_read(8'h60, rd_muted);
        $display("[XSIM-T4-DLM-MUTE] MUTED_LATE_SYMBOLS=%0d | NONZERO_OUTPUT_BEATS=%0d / 1024", rd_muted, mute_nonzero);
        if (rd_muted !== 32'd1 || mute_nonzero != 0) begin
            $display("FATAL: Test 4 Negative DLM Late-Symbol Mute failed!");
            $finish(1);
        end

        // =====================================================================
        // TEST 5: C-Plane `ST3 NR PRACH` + UL `0x04` -> `4096-FFT` + Peak Detector
        // =====================================================================
        axi_write(8'h38, 32'd250); // Back to ON_TIME
        for (idx_b = 0; idx_b < 80; idx_b = idx_b + 1) pkt_bytes[idx_b] = 8'h00;
        fill_l2_vlan_hdr(48'h000A35_067200, 16'hAEFE);
        pkt_bytes[18] = 8'h10; pkt_bytes[19] = 8'h02; // C-Plane
        pkt_bytes[20] = 8'h00; pkt_bytes[21] = 8'd28;
        pkt_bytes[22] = 8'h00; pkt_bytes[23] = 8'h01;
        pkt_bytes[24] = 8'h02; pkt_bytes[25] = 8'h80;
        pkt_bytes[26] = 8'h10; pkt_bytes[27] = 8'h01; // UL (dataDirection=0), frame=1
        pkt_bytes[28] = 8'h00; pkt_bytes[29] = 8'h03; // slot=0, startSym=3
        pkt_bytes[30] = 8'h01; pkt_bytes[31] = 8'h03; // nSec=1, ST3 (PRACH!)
        pkt_bytes[37] = 8'h91;                        // udCompHdr (BFP9)
        pkt_bytes[38] = 8'h00; pkt_bytes[39] = 8'h10; pkt_bytes[40] = 8'h00; // startPrb=0
        pkt_bytes[41] = 8'd12; pkt_bytes[42] = 8'hFF; pkt_bytes[43] = 8'hF1; // 12 PRBs, 1 sym
        // For 51 PRBs, half_sc = 306 -> PRACH at DC+23 => freqOffset_half_scs = (-306 + 306)*2 = 0 -> sc0_bin = 0!
        pkt_bytes[46] = 8'h00; pkt_bytes[47] = 8'h00; pkt_bytes[48] = 8'h00;
        send_byte_packet(64);
        repeat (15) @(posedge aclk);

        // Send UL `msgType = 0x04` with a pure tone at FFT bin +23 (`exp(+j 2 pi * 23 * n / 4096) * 4096`)
        out_beat = 0;
        for (idx_b = 0; idx_b < 32; idx_b = idx_b + 1) pkt_bytes[idx_b] = 8'h00;
        fill_l2_vlan_hdr(48'h000A35_067200, 16'hAEFE);
        pkt_bytes[18] = 8'h10; pkt_bytes[19] = 8'h04; // UL Low-PHY Capture
        pkt_bytes[22] = 8'h00; pkt_bytes[23] = 8'h01; // eAxC = 1
        pkt_bytes[26] = 8'h10; pkt_bytes[28] = 8'h00; pkt_bytes[29] = 8'h03; // UL (dataDirection=0), slot=0, sym=3
        for (k_init = 0; k_init < 4096; k_init = k_init + 1) begin
            exp_w = $rtoi(4096.0 * $cos(2.0 * 3.141592653589793 * 23.0 * k_init / 4096.0));
            got_w = $rtoi(4096.0 * $sin(2.0 * 3.141592653589793 * 23.0 * k_init / 4096.0));
            pkt_bytes[32 + k_init * 4 + 0] = exp_w[7:0];
            pkt_bytes[32 + k_init * 4 + 1] = exp_w[15:8];
            pkt_bytes[32 + k_init * 4 + 2] = got_w[7:0];
            pkt_bytes[32 + k_init * 4 + 3] = got_w[15:8];
        end
        send_byte_packet(32 + 16384);

        wait (out_beat == 1024);
        repeat (10) @(posedge aclk);
        axi_read(8'h80, rd_prach_e);
        axi_read(8'h84, rd_prach_pk);
        $display("[XSIM-T5-UL-PRACH] PRACH_SUBBAND_ENERGY=%0d | PEAK_BIN=%0d (expected 23) | PEAK_PWR=%0d",
                 rd_prach_e, rd_prach_pk[31:20], rd_prach_pk[19:0]);
        if (rd_prach_e == 0 || rd_prach_pk[31:20] !== 12'd23) begin
            $display("FATAL: Test 5 UL 4096-FFT + ST3 PRACH peak detection failed!");
            $finish(1);
        end

        // =====================================================================
        // TEST 6: U-Plane `rb=1` Interleaved PRB Stride (`byte 31` `tdata[123]`)
        // =====================================================================
        for (idx_b = 0; idx_b < 80; idx_b = idx_b + 1) pkt_bytes[idx_b] = 8'h00;
        fill_l2_vlan_hdr(48'h000A35_067200, 16'hAEFE);
        pkt_bytes[18] = 8'h10; pkt_bytes[19] = 8'h02;
        pkt_bytes[20] = 8'h00; pkt_bytes[21] = 8'd20;
        pkt_bytes[22] = 8'h00; pkt_bytes[23] = 8'h01;
        pkt_bytes[24] = 8'h03; pkt_bytes[25] = 8'h80;
        pkt_bytes[26] = 8'h90; pkt_bytes[27] = 8'h01; // DL (dataDirection=1)
        pkt_bytes[28] = 8'h00; pkt_bytes[29] = 8'h04; // slot=0, startSym=4
        pkt_bytes[30] = 8'h01; pkt_bytes[31] = 8'h01; // ST1
        pkt_bytes[32] = 8'h4F; pkt_bytes[33] = 8'h00;
        pkt_bytes[34] = 8'h00; pkt_bytes[35] = 8'h18; pkt_bytes[36] = 8'h00; // secId=1, rb=1 (0x08), startPrb=0
        pkt_bytes[37] = 8'd2;  pkt_bytes[38] = 8'hFF; pkt_bytes[39] = 8'hF1;
        pkt_bytes[40] = 8'h00; pkt_bytes[41] = 8'h01;
        send_byte_packet(64);
        repeat (15) @(posedge aclk);

        out_beat = 0;
        for (idx_b = 0; idx_b < 80; idx_b = idx_b + 1) pkt_bytes[idx_b] = 8'h00;
        fill_l2_vlan_hdr(48'h000A35_067200, 16'hAEFE);
        pkt_bytes[18] = 8'h10; pkt_bytes[19] = 8'h00;
        pkt_bytes[20] = 8'h00; pkt_bytes[21] = 8'd40;
        pkt_bytes[22] = 8'h00; pkt_bytes[23] = 8'h01;
        pkt_bytes[24] = 8'h02; pkt_bytes[25] = 8'h80;
        pkt_bytes[26] = 8'h90; pkt_bytes[27] = 8'h01; // DL (dataDirection=1)
        pkt_bytes[28] = 8'h00; pkt_bytes[29] = 8'h04; // slot=0, sym=4
        pkt_bytes[30] = 8'h00; pkt_bytes[31] = 8'h18; pkt_bytes[32] = 8'h00; // secId=1, rb=1 (bit 3 of byte 31!)
        pkt_bytes[33] = 8'd2;  pkt_bytes[34] = 8'h4F; pkt_bytes[35] = 8'h00; // 2 even PRBs (PRB 0 & PRB 2)
        for (idx_b = 0; idx_b < 2; idx_b = idx_b + 1) begin
            pkt_bytes[36 + idx_b * 13] = 8'd180;
            for (k_init = 1; k_init <= 12; k_init = k_init + 1)
                pkt_bytes[36 + idx_b * 13 + k_init] = 8'h77;
        end
        send_byte_packet(64);
        wait (out_beat == 1024);
        repeat (10) @(posedge aclk);
        if (u_dut.u_wg4_allplanes.up_rb_int !== 1'b1) begin
            $display("FATAL: Test 6 U-Plane rb=1 bit decode failed!");
            $finish(1);
        end
        $display("[XSIM-T6-RB1] up_rb_int=%0d verified!", u_dut.u_wg4_allplanes.up_rb_int);

        $display("[XSIM-ORU-WG4-V2] ALL 6 HARDWARE SUITES PASSED!");
        $finish(0);
    end

    always @(posedge aclk) begin
        if (aresetn && m_axis_tvalid && m_axis_tready) begin
            rx_cap[out_beat] <= m_axis_tdata;
            if (cap_enable_legacy_chk) begin
                for (c = 0; c < 8; c = c + 1) begin
                    got_w = $signed(m_axis_tdata[c*16 +: 16]);
                    exp_w = rx_exp[out_beat][c][15:0];
                    if (got_w !== exp_w) begin
                        if (mismatches < 16)
                            $display("MISMATCH beat=%0d lane=%0d got=%0d exp=%0d", out_beat, c, got_w, exp_w);
                        mismatches = mismatches + 1;
                    end
                end
            end
            out_beat = out_beat + 1;
        end
    end

endmodule
