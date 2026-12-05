# TVI — lời dẫn bản Canva: 12 phút trình bày + 8 phút demo

Bám theo 12 trang đã đọc trên Canva ngày 05/12/2026:
https://www.canva.com/design/DAHc1hrDi-w/2kihXz8vKNy-uf3F3iqxLg/edit

Đây là kịch bản tĩnh, chưa chạy thử lại trên lab qua VPN. Kết quả quá khứ lấy từ `verification/ipv6-qos/verification-summary.json`. Trong phần demo, chỉ kết luận theo output thực tế tại thời điểm trình bày.

## Cách dùng và thời lượng

Slide 11 là màn hình demo. Để có một mạch nói liền nhau, trình bày slide **1–10 → 12**, rồi quay về **11** cho demo. Có thể tự đổi chỗ hai slide cuối trong Canva nếu muốn đi liên tục từ đầu tới cuối. Kịch bản này không sửa bản Canva.

Mốc dưới đây là mục tiêu tập nói, bao gồm chỉ hình và chuyển slide. Đọc tự nhiên, dừng ngắn sau mỗi ý; bấm giờ một lượt để điều chỉnh theo tốc độ của bạn. Nếu đọc nhanh, dùng thời gian còn lại để chỉ đúng luồng trên hình, không thêm các khẳng định chưa có phép đo.

| Slide | Mốc trong phần nói | Thời lượng |
|---|---|---:|
| 1. TVI Network Design | 00:00–00:25 | 25 giây |
| 2. Vấn đề kinh doanh quyết định thiết kế | 00:25–01:15 | 50 giây |
| 3. Ba site, hai đường WAN cho mỗi site | 01:15–02:20 | 65 giây |
| 4. GRE/IPsec nối trực tiếp các site | 02:20–03:30 | 70 giây |
| 5. Phân địa chỉ theo site, định tuyến dựa vào vai trò | 03:30–04:30 | 60 giây |
| 6. Campus HCM tách VLAN | 04:30–06:20 | 110 giây |
| 7. HN & DN | 06:20–07:15 | 55 giây |
| 8. Quy tắc truy cập đi theo nhu cầu nghiệp vụ | 07:15–08:20 | 65 giây |
| 9. QoS và tự động hóa hỗ trợ vận hành | 08:20–09:20 | 60 giây |
| 10. Những chức năng nhóm đã kiểm chứng | 09:20–10:40 | 80 giây |
| 12. Phạm vi đã đạt và hướng hoàn thiện | 10:40–12:00 | 80 giây |
| 11. Demo: đổi gateway, chính sách | 12:00–20:00 | 8 phút |

## Slide 1 — TVI Network Design

**Nói:**

“Em xin trình bày thiết kế mạng cho TechViet Innovations với ba site TP.HCM, Hà Nội và Đà Nẵng. Nhóm tiếp cận từ vấn đề kinh doanh, chuyển thành mục tiêu thiết kế, rồi kiểm chứng các chức năng trên GNS3. Phần đầu tập trung vào kiến trúc và lý do lựa chọn; phần sau là demo kết nối, chính sách truy cập, chuyển gateway và backup bằng Python.”

**Chuyển:** “Trước hết, những vấn đề nào quyết định thiết kế của nhóm?”

## Slide 2 — Vấn đề kinh doanh quyết định thiết kế

**Chỉ hình:** Đọc theo từng hàng: vấn đề bên trái → mục tiêu bên phải.

**Nói:**

“Theo bối cảnh đề bài, mạng cũ có miền lỗi rộng, các nhóm thiết bị có mức tin cậy khác nhau và việc cấu hình thủ công khó duy trì nhất quán.

Nhóm chuyển các vấn đề này thành bốn mục tiêu cụ thể. Thứ nhất, chia VLAN theo vùng để giới hạn broadcast và quản lý từng nhóm thiết bị. Thứ hai, dùng ACL theo luồng nghiệp vụ, vì Guest, IoT và Finance không nên có cùng quyền truy cập. Thứ ba, bố trí cặp gateway HSRP để giảm phụ thuộc vào một thiết bị. Thứ tư, dùng mô hình Python để tạo cấu hình và lưu bằng chứng kiểm tra.

Như vậy, mỗi công nghệ được chọn đều gắn với một vấn đề cần giải quyết. Nhóm sẽ giải thích thiết kế theo chính bốn mục tiêu này.”

## Slide 3 — Ba site, hai đường WAN cho mỗi site

**Chỉ hình:** Ba khung site phía dưới → cặp Edge của mỗi site → hai ISP phía trên. Chỉ MPLS ở cuối phần nói.

**Nói:**

“Slide này trình bày lớp vận chuyển WAN, hay underlay. Phía dưới là ba site; mỗi site có hai router biên. Phía trên là các hạ tầng kết nối bên ngoài, gồm hai ISP và đường bàn giao private L2 được thể hiện trong topology.

Mục tiêu của cặp router biên và hai ISP là có đường truyền thay thế, đồng thời tách vai trò kết nối WAN khỏi mạng người dùng bên trong. Access switch phục vụ endpoint; router biên xử lý các tuyến đi ra khỏi site và chính sách ở ranh giới.

Máy Internet trên hình là mạng ngoài mô phỏng của lab. Với khối MPLS, phạm vi hiện tại là handoff Layer 2; nhóm chưa xây dựng một dịch vụ MPLS L3VPN hoàn chỉnh.

Điều cần phân biệt ở đây là ISP cung cấp khả năng vận chuyển gói tin giữa các đầu WAN. Kết nối logic giữa các mạng nội bộ của TVI được xây dựng phía trên lớp vận chuyển này. Phần đó được thể hiện ở slide tiếp theo.”

## Slide 4 — GRE/IPsec nối trực tiếp các site

**Chỉ hình:** Tam giác Edge01 bên trái, cạnh Hà Nội–Đà Nẵng, rồi tam giác Edge02 bên phải.

**Nói:**

“Trên hạ tầng vừa trình bày, nhóm xây dựng overlay GRE/IPsec. GRE tạo các đường tunnel logic; IPsec bảo vệ lưu lượng trên những tunnel đó. BGP trao đổi prefix giữa các site qua các peer đã cấu hình.

Hai hình thể hiện hai cụm tunnel: cụm chính trên các Edge01 và cụm dự phòng trên các Edge02. Mỗi cụm có dạng full mesh giữa ba site. Vì có tunnel trực tiếp Hà Nội–Đà Nẵng, lưu lượng giữa hai chi nhánh không bắt buộc đi vòng qua router TP.HCM.

Nhóm đã kiểm tra từng cặp site qua từng ISP, gồm ba cặp và hai ISP, tạo thành sáu trường hợp. Đây là bằng chứng hai nhóm đường truyền đều sử dụng được trong các lượt thử riêng. Sáu ca đó chưa phải phép đo thời gian chuyển tự động khi cắt ISP.

Tên gọi chính xác của phần đã triển khai là WAN đa đường với GRE/IPsec và BGP. Controller và cơ chế điều phối chính sách SD-WAN là phần cần phát triển tiếp.”

## Slide 5 — Phân địa chỉ theo site, định tuyến dựa vào vai trò

**Chỉ hình:** Ba khối địa chỉ phía trên → VLAN/subnet → OSPF nội site → BGP ở biên.

**Nói:**

“Địa chỉ được tổ chức theo site. IPv4 dùng ba khối 10.10, 10.20 và 10.30 ở mức /16; IPv6 cũng có một prefix /48 riêng cho từng site. Trong mỗi site, IPv4 chia tiếp bằng VLSM theo từng vùng, còn mỗi VLAN IPv6 có một prefix /64.

Cách tổ chức này giúp nhận diện site, quản lý subnet và tóm tắt route. Các prefix IPv6 2001:db8 trên slide là địa chỉ dùng cho tài liệu và lab.

Về định tuyến, OSPF phục vụ nội bộ site. BGP trao đổi và lọc prefix ở ranh giới site và ISP. Khi đưa route từ BGP vào IGP, nhóm giới hạn những prefix được phép, tránh đưa các tuyến không cần thiết vào mạng nội bộ.

IPv4 và IPv6 được kiểm tra riêng. Việc một họ địa chỉ ping được không đủ để kết luận họ còn lại đã hoạt động. Ngoài ra, lab hiện thu nhỏ số endpoint; kế hoạch địa chỉ cho đầy đủ quy mô người dùng và IoT cần được mở rộng tiếp.”

## Slide 6 — Campus HCM tách VLAN

**Chỉ hình:** Campus dưới trái → cặp Distribution → cặp Core → vùng DMZ → fabric DC bên phải. Không lần theo tất cả dây cùng lúc.

**Nói:**

“TP.HCM có nhiều vùng chức năng nhất nên nhóm phân chia rõ mạng người dùng, mạng biên và trung tâm dữ liệu.

Ở phía dưới bên trái, các access switch phục vụ từng VLAN như Finance, Engineering, Voice và Guest. Hai máy cùng VLAN trao đổi qua lớp access. Khi đi sang subnet khác, host chuyển gói tới gateway ở lớp distribution.

Cặp distribution cung cấp gateway ảo HSRP. Host giữ nguyên địa chỉ gateway khi thiết bị Active thay đổi. ACL được bố trí trên cả hai thành viên để khi chuyển gateway, hệ thống tiếp tục giữ chính sách truy cập. Phần này sẽ là trọng tâm của demo.

Cặp core chuyển tiếp lưu lượng lên WAN và sang các vùng khác. Các đường trunk giữ phạm vi VLAN; Rapid PVST xử lý vòng lặp trong miền Layer 2. LACP gộp các link giữa cặp core. Các đường routed có vai trò định tuyến riêng, nên cần phân biệt cơ chế chống loop Layer 2 với việc chọn đường Layer 3.

DMZ được đặt thành vùng riêng để áp dụng chính sách giữa dịch vụ và mạng nội bộ. Bên phải là fabric DC với hai spine và hai leaf. Mỗi leaf nối tới cả hai spine, tạo đường thay thế khi mất một uplink.

Phạm vi DC hiện tại là fabric Layer 3 có hình leaf–spine; nhóm chưa triển khai EVPN-VXLAN. Các leaf hiện còn kiêm kết nối server và kết nối campus. APP, INFRA hoặc DB vẫn phụ thuộc vào leaf đang gắn vào, nên hai spine chưa loại bỏ được điểm lỗi đó. Kết quả đã kiểm chứng là mất một uplink spine vẫn còn đường thay thế.”

## Slide 7 — HN & DN

**Chỉ hình:** Đà Nẵng bên trái → Hà Nội bên phải; chỉ các VLAN đặc thù trước, rồi phần cấu trúc chung.

**Nói:**

“Hai chi nhánh áp dụng cùng nguyên tắc phân vùng và dự phòng, nhưng thu gọn cấu trúc so với TP.HCM.

Đà Nẵng phục vụ logistics, nên có các VLAN LOG, IoT, Guest và quản trị. Hà Nội phục vụ R&D, nên có các vùng RND, AI, Guest và quản trị. Việc chia vùng phản ánh nhu cầu nghiệp vụ của từng site, thay vì dùng một LAN chung cho mọi thiết bị.

Mỗi chi nhánh có cặp core kết nối tới hai router biên. Access switch có đường lên hai core; HSRP cung cấp gateway dự phòng, STP quản lý miền Layer 2 và OSPF tìm đường trong site.

Cách làm thống nhất giữa các site giúp nhóm dùng lại quy tắc cấu hình và kiểm thử trong Python. Những khác biệt về VLAN, subnet và chính sách được mô tả thành dữ liệu của từng site, thuận tiện cho việc quản lý cấu hình.”

## Slide 8 — Quy tắc truy cập đi theo nhu cầu nghiệp vụ

**Chỉ hình:** Chỉ lần lượt bốn hàng và hướng mũi tên.

**Nói:**

“Phân VLAN mới tạo ranh giới mạng; nhóm tiếp tục xác định vùng nào được phép gọi tới vùng nào.

Guest bị chặn tới Corporate. IoT được phép tới LOG phục vụ nghiệp vụ nhưng bị hạn chế tới vùng quản trị. DMZ bị hạn chế khởi tạo lưu lượng ngược vào Corporate. APP được gọi DB và nhận phản hồi; chiều DB khởi tạo ngược sang APP bị hạn chế theo ACL hiện tại.

Đây là các quy tắc có hướng, được mô phỏng bằng ACL. Chúng chưa thay thế chức năng của NGFW hoặc kiểm soát theo danh tính.

Khi kiểm chứng, nhóm dùng cả ping được phép và ping bị chặn. Ví dụ, trước khi xem Guest tới Finance bị chặn, phải xác nhận Guest và Finance vẫn ping được gateway. Như vậy, một timeout mới có ý nghĩa khi các đường đối chứng vẫn hoạt động.

Một số chính sách còn được kiểm tra sau chuyển gateway để xác nhận thiết bị dự phòng giữ đúng rule. Đây là lý do demo sẽ kiểm tra cả kết nối lẫn chính sách trước và sau lỗi.”

## Slide 9 — QoS và tự động hóa hỗ trợ vận hành

**Chỉ hình:** Cột Voice bên trái trước, quy trình Python bên phải sau.

**Nói:**

“Với Voice, mục tiêu là nhận diện lưu lượng cần ưu tiên khi đi qua WAN. Trong lab, lưu lượng từ subnet Voice được đánh dấu EF tại cổng LAN đi vào cả hai WAN router TP.HCM. Policy ở đầu ra WAN nhận diện DSCP và cấu hình lớp priority 20%.

Nhóm kiểm chứng bằng sự thay đổi của counter đánh dấu và counter lớp EF. Phép thử xác nhận phân loại và lựa chọn lớp QoS; chưa đo độ trễ hay jitter của cuộc gọi khi đường truyền bị nghẽn.

Về tự động hóa, Python giữ mô hình node, kết nối và địa chỉ, từ đó xuất cấu hình, hỗ trợ nạp cấu hình, backup và lưu kết quả kiểm tra. Điều này giúp giảm thao tác lặp lại và có dữ liệu để đối chiếu.

Trong demo, script menu chỉ chuẩn bị node và in hướng dẫn; người trình bày tự ping. Nhóm cũng dành một thao tác riêng để minh họa Python thu running-config và trạng thái interface.”

## Slide 10 — Những chức năng nhóm đã kiểm chứng

**Chỉ hình:** 20 → 42 → 6 → 8 + 8. Giải thích ý nghĩa của mỗi số, không đọc chúng như bốn con số độc lập.

**Nói:**

“Những con số trên slide là kết quả chức năng từ các lượt kiểm thử đã lưu.

Trước hết, nhóm kiểm tra 20 VLAN với 21 host nội bộ. Mỗi host có kiểm tra gateway IPv4 và IPv6, tạo thành 42 kiểm tra logic. Các bài đạt sau khi mạng hội tụ và thử lại khi cần; nhóm không coi một lần ping thành công là đủ cho mọi trường hợp.

Về WAN, ba cặp site được kiểm tra qua hai ISP, tạo thành sáu trường hợp. Kết quả gồm ping hai chiều và kiểm tra bộ đếm IPsec để bổ sung bằng chứng cho đường tunnel được bảo vệ.

Về QoS, trên mỗi WAN router TP.HCM, bài thử ghi nhận tám gói IPv4 và tám gói IPv6 được đánh dấu, cùng mức tăng 16 gói ở lớp EF đầu ra.

Ngoài các số trên, nhóm còn có những tình huống kiểm tra ACL, chuyển gateway và mất một uplink leaf–spine. Guest và IoT có kết quả quan sát ở console; lượt đó chưa lưu đủ JSON chi tiết. DMZ và DC có file kiểm chứng riêng.

Các kết quả này xác nhận chức năng trong phạm vi lab. Chúng chưa đại diện cho tải hàng nghìn người dùng, backbone 40 Gbps hay SLA 99,99%. Phần demo sau đây sẽ cho thấy cách nhóm quan sát một luồng cụ thể.”

## Slide 12 — Phạm vi đã đạt và hướng hoàn thiện

**Chỉ hình:** Cột đã có bằng chứng trước, rồi cột phát triển tiếp. Sau phần nói, chuyển về slide 11.

**Nói:**

“Từ các kết quả vừa trình bày, nhóm đã xây dựng được nền tảng mạng ba site, có định tuyến dual-stack, phân vùng truy cập, kết nối GRE/IPsec, QoS và các công cụ tự động hóa. Một số tình huống chuyển gateway và mất uplink cũng đã được kiểm chứng.

Điểm nhóm muốn nhấn mạnh là mỗi quyết định thiết kế đều gắn với một vấn đề: VLAN hỗ trợ phân vùng, HSRP hỗ trợ dự phòng gateway, ACL thể hiện nhu cầu truy cập, còn Python hỗ trợ quản lý cấu hình và thu bằng chứng.

Phần hoàn thiện tiếp gồm EVPN-VXLAN và dự phòng kết nối server ở DC; SD-WAN, NGFW/ZTNA và wireless; kiểm chứng dịch vụ DHCP/DNS; cùng các phép đo tải, độ trễ, jitter và hội tụ. Kế hoạch địa chỉ cũng cần được mở rộng theo quy mô endpoint của đề.

Nhóm xác định rõ phạm vi đã làm để có thể đối chiếu bằng kết quả thực tế và tiếp tục phát triển trên cùng nền tảng.

Sau đây em chuyển sang phần demo. Trong tám phút, em sẽ lần lượt kiểm tra hai host Finance, gateway dual-stack, chính sách Guest, chuyển gateway và backup cấu hình bằng Python. Các node đã được boot sẵn để tập trung thời gian vào hành vi của mạng.”

## Chuẩn bị demo trước giờ — không tính vào 8 phút

Chỉ thực hiện phần này khi bạn quyết định kết nối lab. Kịch bản này không tự thực thi các lệnh.

1. Bắt đầu với lab đã STOP. Chạy từ thư mục repository:

```bash
python3 demo_tvi_manual.py
```

2. Nhập mật khẩu GNS3 ở prompt ẩn. Chờ READY rồi mở các phiên Telnet theo host/port thực tế script in. Không đoán hoặc ghi cố định port console.
3. Profile mặc định dùng chung 4 QEMU: `HCMC-DIST-SW01`, `HCMC-DIST-SW02`, `HCM-ASW-FIN`, `HCM-ASW-GUEST`; cùng 3 VPCS: `HCM-FIN-1`, `HCM-FIN-2`, `HCM-HOST-GUEST`. Khoảng 4096 MiB RAM QEMU theo template hiện tại. Giữ cụm nóng suốt demo.
4. Chuẩn bị terminal menu, Fin1, Guest, Dist01 và Dist02. Có thêm terminal shell để chạy backup. Sắp xếp cửa sổ trước giờ.
5. Trước khi bắt đầu: SVI `Vlan60` ở Dist01 phải `no shutdown`; kiểm tra gateway và vai trò HSRP đã ổn định. Chưa ổn định thì chưa bắt đầu bấm giờ.
6. Không chuyển sang bài 7–9 trong phần chính: DC/WAN/QoS cần đổi cụm node và tốn thời gian boot. Dùng log đã lưu để giải thích các kết quả đó.

### Địa chỉ cầm tay

| Đối tượng | IPv4 | IPv6 |
|---|---|---|
| Finance 1 | 10.10.1.70 | 2001:db8:10:2::6 |
| Finance 2 | 10.10.1.71 | 2001:db8:10:2::7 |
| Gateway Finance | 10.10.1.65 | 2001:db8:10:2::1 |
| Guest | 10.10.40.10 | 2001:db8:10:7::a |
| Gateway Guest | 10.10.40.1 | 2001:db8:10:7::1 |

## Slide 11 — kịch bản demo 8 phút

Các mốc dưới đây tính từ lúc bắt đầu demo, tức cộng thêm 12 phút vào đồng hồ toàn bài. Đây là ngân sách thời gian dự kiến, chưa phải thời lượng đã đo trên một lượt chạy mới.

| Mốc demo | Chọn trong menu | Mục tiêu và kết quả cần quan sát |
|---|---|---|
| 00:00–00:30 | Giới thiệu cụm đã READY | 4 QEMU và 3 VPCS; menu không tự ping/config |
| 00:30–01:20 | `1` — finance-l2 | Fin1 → Fin2: IPv4/IPv6 REPLY |
| 01:20–02:05 | `2` — finance-gateway | Fin1 → gateway IPv4/IPv6 REPLY |
| 02:05–03:20 | `4` — guest-policy | Guest → gateway REPLY; Guest → Finance BLOCK |
| 03:20–05:30 | `5` — guest-failover | Tắt SVI Guest ở Dist01; Dist02 Active; gateway vẫn REPLY, policy vẫn BLOCK |
| 05:30–06:20 | `6` — restore-check | Khôi phục SVI, xem vai trò và ping lại gateway |
| 06:20–07:40 | Terminal shell — backup | Python thu cấu hình/interface và ghi file timestamp, log |
| 07:40–08:00 | Menu `q` | Dừng node do phiên bật và kết thúc |

### 00:00–00:30 — giới thiệu

“Em dùng một cụm node đã boot sẵn. Script Python ở đây chỉ điều phối start/stop và in địa chỉ, mục tiêu cùng kết quả mong đợi. Em tự thao tác ping và quan sát thiết bị. Nhóm kiểm tra năm tình huống trên cùng cụm này để không mất thời gian boot lại.”

### 00:30–01:20 — bài 1: hai host Finance cùng VLAN

Ở terminal menu, nhập `1`. Trên **HCM-FIN-1**:

```text
ping 10.10.1.71 -c 3 -w 3000
ping 2001:db8:10:2::7 -c 3 -w 3000
```

**Mong đợi:** có đủ trả lời sau hội tụ ở cả hai họ địa chỉ.

**Nói trước lệnh:** “Bài đầu kiểm tra hai host Finance trong cùng VLAN. Luồng này kiểm tra kết nối nội bộ qua access switch, chưa chứng minh định tuyến giữa các subnet.”

**Nói sau khi thấy REPLY:** “Hai host trao đổi được bằng IPv4 và IPv6. Em tiếp tục kiểm tra tới gateway.”

### 01:20–02:05 — bài 2: gateway Finance

Menu nhập `2`. Trên **HCM-FIN-1**:

```text
ping 10.10.1.65 -c 3 -w 3000
ping 2001:db8:10:2::1 -c 3 -w 3000
```

**Mong đợi:** REPLY ở cả hai họ địa chỉ.

**Nói:** “Host dùng địa chỉ gateway ảo. Khi thay đổi thiết bị Active, địa chỉ mà host sử dụng vẫn giữ nguyên. Đây cũng là ping đối chứng để xác nhận phía Finance đang hoạt động trước khi thử luồng bị chặn.”

### 02:05–03:20 — bài 4: Guest được tới gateway, bị chặn tới Finance

Menu nhập `4`. Trên **HCM-HOST-GUEST**, kiểm tra đối chứng trước:

```text
ping 10.10.40.1 -c 3 -w 3000
ping 2001:db8:10:7::1 -c 3 -w 3000
```

**Mong đợi:** REPLY. Sau đó thử luồng bị chặn:

```text
ping 10.10.1.70 -c 3 -w 3000
ping 2001:db8:10:2::6 -c 3 -w 3000
```

**Mong đợi:** không có echo reply; có thể hiện timeout hoặc thông báo bị cấm truy cập.

**Nói:** “Guest tới được gateway, còn gateway Finance vừa được kiểm tra thành công. Trong điều kiện đối chứng đó, luồng Guest tới Finance bị chặn, phù hợp chính sách phân vùng. Một timeout đứng riêng lẻ sẽ chưa đủ để kết luận ACL hoạt động.”

### 03:20–05:30 — bài 5: chuyển gateway, kiểm tra lại cùng chính sách

Menu nhập `5`. Trên **cả Dist01 và Dist02**, đọc trạng thái:

```text
show standby brief
```

**Baseline mong đợi sau hội tụ:** với VLAN Guest, Dist01 Active, Dist02 Standby; xem cả group IPv4 và IPv6. IPv4 group 60; IPv6 group 1060.

**Nói trước lỗi:** “Em giả lập mất SVI gateway của riêng VLAN Guest trên Dist01. Đây là sự cố gateway, không phải tắt toàn bộ switch hay cắt ISP.”

Trên **HCMC-DIST-SW01**:

```text
configure terminal
interface Vlan60
shutdown
end
```

Trên **HCMC-DIST-SW02**:

```text
show standby brief
```

Chờ thấy group Guest chuyển **Active**. Trên **Guest**, lặp lại đúng bộ lệnh trước lỗi:

```text
ping 10.10.40.1 -c 3 -w 3000
ping 2001:db8:10:7::1 -c 3 -w 3000
ping 10.10.1.70 -c 3 -w 3000
ping 2001:db8:10:2::6 -c 3 -w 3000
```

**Mong đợi:** gateway vẫn REPLY; Guest → Finance vẫn BLOCK.

**Chỉ nói sau khi thấy output phù hợp:** “Dist02 đã nhận vai trò Active. Host tiếp tục dùng cùng địa chỉ gateway, và chính sách chặn Guest tới Finance vẫn được duy trì. Bài thử này xác nhận cả khả năng chuyển gateway lẫn việc giữ ACL trong tình huống vừa thực hiện.”

Nếu thấy mất gói trong thời gian chuyển vai, nói rõ đó là giai đoạn hội tụ; kiểm tra lại sau khi trạng thái ổn định. Không nói “không mất gói” hoặc đưa ra thời gian hội tụ nếu chưa đo.

### 05:30–06:20 — bài 6: khôi phục

Trên **Dist01**, thực hiện:

```text
configure terminal
interface Vlan60
no shutdown
end
show standby brief
```

Menu nhập `6`. Sau hội tụ, đối chiếu vai trò trên hai Dist và thử lại gateway Guest. Nếu đủ thời gian, lặp lại cả gateway Finance theo thẻ bài 6.

```text
ping 10.10.40.1 -c 3 -w 3000
ping 2001:db8:10:7::1 -c 3 -w 3000
```

**Nói:** “Em khôi phục interface và kiểm tra lại trạng thái. Quá trình kiểm thử gồm baseline, gây lỗi, quan sát, khôi phục và xác nhận lại. Em không lưu cấu hình startup trong lúc đang giả lập lỗi.”

### 06:20–07:40 — minh họa automation bằng backup

Giữ terminal menu mở để các node tiếp tục chạy. Đóng phiên Telnet thủ công đang chiếm **Dist01** trước khi Python truy cập console đó. Chạy ở terminal shell khác, từ thư mục repository:

```bash
python3 build_tvi_ha.py \
  --host 10.8.0.1 --port 3080 --user admin --password - \
  --project-id 29e8ca61-13ca-4f96-80c2-d24665aadadb \
  --backup HCMC-DIST-SW01 --backup-dir backups
```

Nhập mật khẩu GNS3 ở prompt ẩn. Đây là thao tác **thu trạng thái**, không nạp lại cấu hình. Đợi script in đường dẫn hai file mới; mở đúng các file vừa được in bằng editor hoặc trình quản lý file:

- `HCMC-DIST-SW01_<timestamp>_backup.cfg`: running-config.
- `HCMC-DIST-SW01_<timestamp>_interfaces.txt`: `show ip interface brief`.
- `backups/automation.log`: sự kiện PASS/FAIL của thao tác backup.

**Nói trước khi chạy:** “Phần automation được minh họa bằng thu cấu hình và trạng thái interface tự động, sau đó lưu file có timestamp và ghi log. Ở lab này script sử dụng console GNS3; đây chưa phải một workflow SSH production hoàn chỉnh.”

**Chỉ nói sau khi thấy file mới hợp lệ:** “Đây là hai file vừa được tạo trong lượt chạy hiện tại. Nhóm có thể dùng dữ liệu này để đối chiếu trạng thái và quản lý các bản cấu hình.”

Nếu thao tác không hoàn thành trong ngân sách thời gian, chuyển sang file đã lưu và nói rõ đó là bằng chứng của lượt trước. Không gọi file cũ là kết quả vừa chạy. Không cần demo lại toàn bộ deploy; thao tác đó phải boot và xử lý nhiều node hơn.

### 07:40–08:00 — kết thúc

Ở menu nhập `q`, để script dừng các node do phiên bật và khôi phục thiết lập auto-close.

**Nói:** “Phần demo vừa kiểm tra kết nối dual-stack, phân vùng Guest, chuyển gateway trong khi giữ chính sách và thu cấu hình bằng Python. Nhóm xin kết thúc tại phạm vi đã quan sát được và sẵn sàng giải thích thêm một luồng trên sơ đồ.”

Nếu một bài chưa đạt trong lượt demo, thay câu trên bằng: “Trong lượt này, các bài ... đã đạt; bài ... chưa đạt và nhóm cần kiểm tra tiếp.”

## Khi mạng chậm hoặc output chưa đúng

- Kiểm tra đúng node nguồn, đúng IP và trạng thái HSRP/route; thử tối đa 2–3 lượt sau hội tụ.
- Nếu ping gateway đối chứng cũng lỗi, chưa kết luận timeout tới Finance là do ACL.
- Sau tình huống lỗi, ưu tiên `no shutdown` ở Dist01 trước khi chuyển phần khác hoặc thoát.
- Nếu lab không sẵn sàng trước giờ, chuyển phần live sang giải thích bằng sơ đồ và log đã lưu. Công bố rõ đang dùng bằng chứng trước đó; không gọi đây là demo live thành công.
- Việc boot node và thử lại qua mạng chậm có thể vượt 8 phút. Phân bổ thời gian trong tài liệu là kế hoạch, chưa phải cam kết thời lượng thực tế.

## Các câu cần tránh và cách nói chính xác

| Tránh khẳng định | Cách nói có bằng chứng |
|---|---|
| Đã hoàn thành EVPN-VXLAN | DC hiện là fabric L3 có leaf–spine; EVPN-VXLAN là phần tiếp theo. |
| Sáu ca WAN chứng minh chuyển ISP tự động | Sáu ca kiểm tra ba cặp site qua từng ISP; cần bài lỗi ISP riêng để đo chuyển đường. |
| Hai spine đã loại bỏ mọi điểm lỗi đơn | Đã thử dự phòng một uplink spine; server vẫn phụ thuộc leaf gắn vào. |
| Ping đã chứng minh chất lượng cuộc gọi | Ping và counter xác nhận marking/class QoS; chưa đo VoIP khi nghẽn. |
| Mọi bài đều có log JSON hoàn chỉnh | Guest/IoT có quan sát console; lượt bị ngắt chưa lưu đủ JSON chi tiết. |
| Script menu tự cấu hình VLAN | Script menu chuẩn bị node; generator/deploy và backup là các chức năng riêng. |
| Đã đáp ứng 10.000 IoT và 99,99% uptime | Đó là mục tiêu thiết kế; lab chưa chứng minh tải và SLA tương ứng. |

## Nguồn đối chiếu

- Bản Canva được người dùng cung cấp, 12 trang đã đọc; slide 3 là WAN transport/underlay, slide 4 là GRE/IPsec overlay, slide 6 là HCM có cả DC, slide 7 là HN/DN.
- `verification/ipv6-qos/verification-summary.json`: phạm vi và kết quả kiểm chứng trước đó.
- `demo_tvi_manual.py`: số bài, cụm node, IP, probe và thao tác khôi phục.
- `build_tvi_ha.py`, hàm `backup_live`: lệnh CLI và các file đầu ra của thao tác backup.
- `configs/ipv6-addressing.md`: subnet, gateway, HSRP IPv6 và phạm vi dual-stack.
