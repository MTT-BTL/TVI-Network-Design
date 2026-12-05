# Kịch bản thuyết trình TVI, 15–20 phút

12 slide, lời dẫn chính khoảng 17 phút. Boot lab trước giờ trình bày, không tính boot vào thời lượng. Nội dung trên slide là các nhãn và sơ đồ trong PowerPoint; lời nói dưới đây nằm trong Speaker Notes và có thể chỉnh theo cách diễn đạt của bạn.

## Chuẩn bị

Mở VPN khi bạn quyết định demo. Chạy `python demo_tvi_manual.py`, nhập mật khẩu GNS3 khi được hỏi. Chờ READY rồi mở Telnet ở terminal khác. Default có 6 bài nhẹ chung một cụm 4 QEMU khoảng 4096 MiB. Dùng `--profile all` để xem 9 bài; ba bài cuối cần đổi cụm và boot lâu hơn. Trong 15–20 phút, ưu tiên số 4 và 5, rồi khôi phục ở số 6.

Slide không chứa block cấu hình. Câu lệnh shutdown/no shutdown chỉ có ở hướng dẫn terminal và phần thao tác dưới đây. Không chạy write memory trong trạng thái giả lập lỗi.

## Slide 1: TVI: thiết kế mạng doanh nghiệp

**Mốc thời gian:** 00:00–00:30. **Ý trên slide:** Từ nhu cầu ba site tới một lab có thể kiểm chứng

Em xin trình bày theo chuỗi vấn đề, lựa chọn thiết kế và bằng chứng kiểm thử. Mạng TVI có ba bối cảnh khác nhau: văn phòng và trung tâm dữ liệu ở TP.HCM, R&D ở Hà Nội, logistics và IoT ở Đà Nẵng. Nhóm tách việc thiết kế kiến trúc khỏi việc nhập từng dòng lệnh. Trong phần này, em tập trung giải thích vì sao chọn từng lớp giải pháp và chỉ ra phạm vi lab đã chứng minh được.

## Slide 2: Vấn đề kinh doanh quyết định thiết kế

**Mốc thời gian:** 00:30–02:00. **Ý trên slide:** Phân vùng, khả dụng và đường đi phải có mục tiêu rõ

Theo đề, mạng cũ phẳng khiến broadcast và sự cố lan rộng. Người dùng Guest, thiết bị IoT và dữ liệu tài chính lại có mức tin cậy khác nhau. Nếu chỉ mở kết nối toàn mạng thì ping có thể thành công nhưng hệ thống vẫn không đạt yêu cầu bảo mật.
Nhóm chuyển từng vấn đề thành một quyết định. Broadcast và miền lỗi dẫn tới chia VLAN. Rủi ro mất gateway dẫn tới dùng cặp gateway. Nhu cầu trao đổi giữa ba site dẫn tới định tuyến nội bộ riêng với định tuyến liên site. Nhu cầu mở rộng dẫn tới địa chỉ phân cấp và cấu hình từ một mô hình Python.
Các mốc 4.000 người dùng, 10.000 IoT, backbone 10/40 Gbps và uptime 99,99% là mục tiêu của đề bài. Lab hiện chưa phải một phép đo chứng minh những mức tải và SLA đó. Em sẽ phân biệt mục tiêu thiết kế với kết quả đã kiểm thử.

## Slide 3: Ba site, hai đường WAN cho mỗi site

**Mốc thời gian:** 02:00–03:30. **Ý trên slide:** Campus và WAN có ranh giới chức năng riêng

Trên hình, mỗi site có mạng LAN và hai router biên nối vào hai ISP. TP.HCM còn có vùng trung tâm dữ liệu. Hà Nội ưu tiên luồng R&D; Đà Nẵng có LOG và IoT. Vì nhu cầu khác nhau, nhóm không kéo một mạng Layer 2 duy nhất qua cả ba địa điểm.
Mỗi site là một miền quản lý địa chỉ và định tuyến. Router biên nhận các prefix cần thiết từ site khác, sau đó đưa route được phép vào IGP của site mình. Như vậy access switch không phải biết toàn bộ chính sách nhà mạng.
Đường Internet trong lab dùng một máy EXT mô phỏng. Hình này là sơ đồ logic, đã rút gọn nhiều link vật lý. Hai ISP đều đã được kiểm tra riêng. Đường bàn giao MPLS có trong topology dưới dạng L2; nhóm chưa triển khai MPLS L3VPN hay một controller SD-WAN hoàn chỉnh.

## Slide 4: Campus tách VLAN và giữ gateway dự phòng

**Mốc thời gian:** 03:30–05:00. **Ý trên slide:** Access phục vụ endpoint, distribution làm gateway, core chuyển tiếp

Access switch nối các thiết bị trong từng VLAN. Distribution chứa các SVI và gateway của vùng người dùng. Cặp core phục vụ các tuyến đi tiếp tới WAN và DC. Hai máy cùng VLAN có thể trao đổi qua access switch; khi ra ngoài subnet, host phải dùng gateway.
Host sử dụng địa chỉ gateway ảo của HSRP. Router hoặc switch Active xử lý lưu lượng; thành viên còn lại sẵn sàng nhận vai trò. Điểm quan trọng là ACL phải có ở cả hai thành viên. Nếu chỉ cấu hình bảo mật trên thiết bị chính, sau failover mạng có thể thông nhưng mất chính sách.
Các trunk giữ ranh giới VLAN, Rapid PVST xác định root ở distribution theo cấu hình. LACP gộp các link giữa cặp core; topology cũng có các cặp LACP ở core chi nhánh. Đây là cấu hình đã triển khai. Trong bài demo ngắn, em sẽ trực tiếp chứng minh chuyển gateway, không khẳng định đã thử mọi kiểu hỏng link của campus.

## Slide 5: Địa chỉ theo site, định tuyến theo vai trò

**Mốc thời gian:** 05:00–06:30. **Ý trên slide:** VLSM cho IPv4, prefix /64 cho từng VLAN IPv6

Ba site dùng các khối IPv4 10.10, 10.20 và 10.30 ở mức /16. IPv6 cũng phân theo site bằng các prefix tài liệu 2001:db8:10, :20 và :30 ở mức /48. Trong từng site, IPv4 chia tiếp bằng VLSM theo vùng; mỗi VLAN IPv6 có /64 riêng.
Cách phân cấp này giúp nhìn địa chỉ biết site và thuận lợi cho tóm tắt route. Tuy nhiên, có không gian địa chỉ không đồng nghĩa đã chứng minh đủ năng lực xử lý cho hàng nghìn endpoint. Năng lực cần đo thêm theo dịch vụ và phần cứng.
OSPF phục vụ việc tìm đường trong site, còn BGP trao đổi prefix với site khác và ISP. Prefix remote được lọc trước khi redistribute vào OSPF. Khi test, nhóm chờ đúng summary remote xuất hiện thay vì coi có default route là đã sẵn sàng. IPv4 và IPv6 cần được kiểm tra độc lập vì một họ địa chỉ hoạt động không chứng minh họ còn lại đã đúng.

## Slide 6: GRE/IPsec nối trực tiếp các site

**Mốc thời gian:** 06:30–08:00. **Ý trên slide:** Tách đường truyền của ISP khỏi đường logic liên site

ISP cung cấp đường vận chuyển bên dưới. GRE tạo đường logic giữa các router site, còn IPsec bảo vệ lưu lượng trên các tunnel đó. BGP trao đổi các mạng site qua những peer đã cấu hình. Đây là overlay GRE/IPsec của lab, không phải một sản phẩm SD-WAN có controller.
Ba cặp TP.HCM–Hà Nội, TP.HCM–Đà Nẵng và Hà Nội–Đà Nẵng đều có bài kiểm tra qua từng ISP. Cặp Hà Nội–Đà Nẵng không cần bật router TP.HCM để trao đổi. Điều này thể hiện việc tránh phụ thuộc đường đi qua HQ cho luồng liên chi nhánh.
Với IPv6, native peer ISP chỉ cấp prefix mạng ngoài mô phỏng vào site. Các summary site remote đi qua peer GRE được bảo vệ để tránh bypass IPsec. Khi trình bày bằng chứng, em dùng ping hai chiều và bộ đếm encaps/decaps. Ping chứng minh reachability; counter IPsec bổ sung bằng chứng cho lớp bảo vệ đường truyền.

## Slide 7: DC hiện tại là fabric L3 có hai spine

**Mốc thời gian:** 08:00–09:30. **Ý trên slide:** Leaf nối cả hai spine, server hiện vẫn gắn một leaf

Hai leaf có kết nối tới cả hai spine. Luồng APP–DB có đường qua spine và có đường còn lại khi một uplink bị shutdown. Các link lên campus core cũng tồn tại trong topology hiện tại; sơ đồ này lược đi các uplink campus để tập trung vào fabric và tránh quá nhiều dây.
Tên thiết bị là Border Leaf nhưng lab đang gom vai trò kết nối server và kết nối campus. Nhóm gọi chính xác đây là fabric L3 có hình spine–leaf. Nhóm chưa dựng EVPN-VXLAN với VTEP và control plane EVPN.
Server APP và INFRA hiện ở một leaf, DB ở leaf còn lại. Vì vậy mất một leaf vẫn là điểm lỗi của các server gắn vào nó. Hai spine không tự giải quyết điểm lỗi này. Kết quả đã có là dự phòng uplink spine. Bước chuẩn hóa tiếp theo là tách rõ border leaf, server leaf và thiết kế dual-homing với cơ chế phù hợp image hỗ trợ. Em sẽ không dùng kết quả hỏng uplink để khẳng định đã loại bỏ toàn bộ điểm lỗi đơn.

## Slide 8: Quy tắc truy cập đi theo nhu cầu nghiệp vụ

**Mốc thời gian:** 09:30–10:30. **Ý trên slide:** Kiểm tra cả luồng được phép và luồng bị chặn

Guest cần bị tách khỏi nội bộ. IoT được tới LOG phục vụ nghiệp vụ nhưng bị chặn tới quản trị. Finance có thể gọi vào DMZ, còn DMZ bị hạn chế khởi tạo ngược. APP được gọi DB và nhận phản hồi, trong khi DB không được tự ping ngược sang APP theo ACL hiện tại.
Đây là các quy tắc có hướng. Nhóm dùng ping gateway và ping đối chứng trước khi kết luận một timeout là do ACL. Nếu cả mạng đã mất kết nối thì timeout không chứng minh chính sách đúng.
ACL trong lab là lọc theo rule, chưa thay thế NGFW, kiểm soát danh tính hoặc ZTNA. Các cơ chế đó thuộc phần mở rộng của kiến trúc doanh nghiệp.

## Slide 9: QoS và tự động hóa hỗ trợ vận hành

**Mốc thời gian:** 10:30–11:30. **Ý trên slide:** Đánh dấu ở nơi lưu lượng đi qua, kiểm chứng bằng counter

Lưu lượng từ subnet Voice được đánh dấu EF ở cổng LAN đi vào cả hai router WAN TP.HCM. Hàng đợi WAN nhận diện DSCP và có policy priority 20%. Nhóm đã kiểm chứng marking và class counter với ping mô phỏng. Kết quả đó chưa phải phép đo độ trễ hoặc jitter của cuộc gọi khi nghẽn.
Python giữ mô hình node, dây nối, địa chỉ và quy tắc, rồi xuất config, nạp cấu hình và lưu bằng chứng. Script demo hôm nay chỉ chuẩn bị node và in hướng dẫn để người thuyết trình tự thao tác. Nó không thay thế script deploy, cũng không tự kết luận PASS. Cách tách này giúp mình quan sát luồng mạng mà không bị lẫn với thao tác tự động cấu hình.

## Slide 10: Những chức năng nhóm đã kiểm chứng

**Mốc thời gian:** 11:30–12:30. **Ý trên slide:** Kết quả chức năng trên topology GNS3 hiện tại

Lab có 63 node và 102 link khớp mô hình. Hai mươi VLAN với 21 host nội bộ đã qua 42 kiểm tra gateway IPv4 và IPv6. Sáu trường hợp liên site, tức ba cặp site qua hai ISP, đều đạt ping hai chiều và kiểm tra IPsec.
Trên hai router WAN TP.HCM, mỗi router đã ghi nhận tăng 8 gói IPv4 được đánh dấu, 8 gói IPv6 và 16 gói EF egress trong bài đo. Guest ở ba site và IoT đã qua kiểm tra trước/sau chuyển gateway. DMZ và APP–DB có kiểm tra riêng; uplink Leaf01–Spine01 cũng đã được shutdown và khôi phục để kiểm tra đường còn lại.
Các con số là bằng chứng chức năng, không đại diện cho 4.000 người dùng thật hay backbone 40 Gbps. Log Guest/IoT được ghi nhận ở console của lượt bị ngắt; báo cáo tổng hợp ghi rõ điểm này thay vì giả định mọi bài có cùng một file log hoàn chỉnh.

## Slide 11: Demo: đổi gateway, giữ nguyên chính sách

**Mốc thời gian:** 12:30–16:00. **Ý trên slide:** Minh họa chuyển gateway trên cụm Guest–Finance

CHỌN MỘT CÁCH TRÌNH BÀY, KHÔNG ĐỌC CẢ HAI.
Nếu trình bày offline: Em xin minh họa trình tự kiểm chứng trên sơ đồ. Hôm nay phần này không kết nối trực tiếp tới lab. Các kết quả ở slide trước là dữ liệu đã thu từ những lượt kiểm thử, còn hình này giúp giải thích điều gì cần quan sát khi chuyển gateway. Trước lỗi, Guest và Finance đều phải ping được gateway; Guest tới Finance phải bị chặn. Sau khi tắt SVI Guest ở Dist01, Dist02 nhận vai trò Active. Kết quả mong đợi là gateway tiếp tục trả lời và ACL vẫn chặn Guest tới Finance. Em nhấn mạnh rằng dự phòng cần giữ cả kết nối lẫn chính sách. Khi khôi phục SVI, phải xem lại vai trò và kiểm tra lại đường truyền. Với dữ liệu đã lưu, nhóm ghi nhận Guest và IoT qua kiểm tra ở console, còn DMZ có file kiểm chứng failover riêng. Đây là bằng chứng từ lần kiểm thử trước, không phải output live hôm nay.
Nếu lab đã được boot sẵn và có thời gian, dùng cách live sau:
Bây giờ em dùng cụm Guest–Finance đã boot sẵn. Trong terminal script, em có thể nhấn Enter hoặc nhập số bài. Script in rõ node, nguồn, đích, câu lệnh và kết quả mong đợi. Em tự mở Telnet để đối chiếu.
Đầu tiên, em chọn bài 4. Em ping gateway của Guest và Finance để chứng minh hai vùng có kết nối. Sau đó từ Guest ping tới Finance, kết quả mong đợi là bị chặn. Khi cần tiết kiệm thời gian, em chọn một lệnh IPv4 và một lệnh IPv6 thay vì đọc toàn bộ danh sách.
Em chọn bài 5 và quan sát show standby trên hai distribution switch. Em tự shutdown SVI Guest của Dist01. Sau khi Dist02 Active và mạng hội tụ, em lặp lại ping gateway và ping bị chặn. Mục tiêu là chứng minh dự phòng đường đi đồng thời giữ ACL.
Cuối cùng, em thực hiện no shutdown theo phần khôi phục của script, chọn bài 6 để đối chiếu lại trạng thái. Em không write memory khi giả lập lỗi. Nếu thầy yêu cầu mất uplink thay vì gateway, em có bài 7 cho uplink Leaf01–Spine01; cần boot cụm DC trước, nên em không chuyển sang cụm đó ngay trong phần demo ngắn.

## Slide 12: Phạm vi đã đạt và hướng hoàn thiện

**Mốc thời gian:** 16:00–17:00. **Ý trên slide:** Tiếp tục từ bằng chứng chức năng tới kiểm thử tải và dịch vụ

Nhóm đã có một lab chia vùng, định tuyến dual-stack và bảo vệ các đường liên site, có những tình huống dự phòng được kiểm chứng. Những lựa chọn này xuất phát từ miền lỗi, chính sách truy cập và nhu cầu vận hành của từng site.
Bước tiếp theo của DC là triển khai EVPN-VXLAN và xử lý dual-homing ở leaf. WAN còn cần controller SD-WAN hoặc MPLS L3VPN đúng nghĩa nếu bám đầy đủ mục tiêu công nghệ trong đề. Bảo mật cần bổ sung NGFW và ZTNA, còn wireless/WLC cần một lab phù hợp. Dịch vụ DHCP/DNS và các luồng ứng dụng cũng cần bài kiểm tra riêng vì demo hiện dùng địa chỉ tĩnh và ping số.
Về chất lượng, nhóm cần đo tải, thời gian hội tụ, độ trễ và jitter rồi mới có cơ sở đánh giá các mục tiêu 10/40 Gbps hay 99,99%. Em xin kết thúc bằng phạm vi có bằng chứng này và sẵn sàng giải thích một luồng cụ thể trên sơ đồ.

## Thao tác live cầm tay

Bài 4: mở Guest, Finance, Dist01 và Dist02 từ địa chỉ Telnet mà script in. Guest `10.10.40.10` / `2001:db8:10:7::a`; Finance `10.10.1.70` / `2001:db8:10:2::6`. Ping gateway Guest `10.10.40.1` và `2001:db8:10:7::1` phải trả lời. Ping từ Guest tới Finance phải bị chặn.

Bài 5: trên Dist01 dùng `conf t`, `interface Vlan60`, `shutdown`, `end`. Quan sát `show standby` ở Dist02, rồi lặp lại cùng ping. Khôi phục bằng `conf t`, `interface Vlan60`, `no shutdown`, `end`. Chọn bài 6. Lưu ý: VLAN Guest là 60 trong model hiện tại, không đoán từ thứ tự prefix IPv6.

Nếu lần đầu chưa thông: kiểm tra show ip/show ipv6, đợi trạng thái HSRP/route ổn định, thử 2–3 lượt. Nếu vẫn không đúng, nói rõ bài chưa đạt và dùng log đã có để giải thích; không gọi timeout là bằng chứng ACL khi ping đối chứng cũng lỗi.

## Trả lời câu hỏi ngắn

**OSPF và BGP khác vai trò gì?** OSPF tìm đường trong site; BGP trao đổi và lọc prefix ở ranh giới site/ISP. Có route chưa đủ, phải thử dữ liệu đi qua.

**GRE có mã hóa không?** Trong lab, GRE tạo đường logic và IPsec cung cấp lớp bảo vệ cho tunnel. Bằng chứng gồm ping và encaps/decaps.

**Có phải SD-WAN hoàn chỉnh?** Chưa. Lab có đa đường ISP và GRE/IPsec/BGP. Controller và chính sách SD-WAN cần triển khai tiếp.

**Có phải EVPN-VXLAN?** Chưa. Hiện là fabric L3 có leaf–spine. Chưa có VTEP và control plane EVPN.

**Vì sao server còn điểm lỗi đơn?** Hai spine tạo đường đi thay thế, nhưng mỗi server hiện gắn một leaf. Mất leaf đó vẫn ảnh hưởng server. Dual-homing và cơ chế phù hợp là bước sau.

**Ping chứng minh QoS được không?** Ping từ subnet Voice chứng minh marking và counter class/queue. Độ trễ VoIP khi nghẽn cần phép đo tải, latency và jitter riêng.

**Script demo có cấu hình mạng không?** Không. Nó điều phối start/stop và in hướng dẫn. Script deploy/config generator mới là phần nạp baseline.

**Vì sao IPv6 từng mất gói?** Đã phát hiện tương tác Neighbor Discovery của VPCS. Overlay neighbor tĩnh lấy MAC thực tế đã giúp probe dài đạt đủ gói. Đây là cấu hình tương thích simulator, cần refresh khi thay VPCS/MAC.

## Nguồn và phạm vi

Số liệu lấy từ `verification/ipv6-qos/verification-summary.json`; chi tiết phạm vi và file bằng chứng có trong đó. Guest/IoT có quan sát PASS ở console của lượt bị ngắt, báo cáo ghi rõ giới hạn lưu log. Chưa có bằng chứng đo tải 10/40 Gbps, SLA 99,99%, NGFW/ZTNA/WLC, EVPN-VXLAN hoặc MPLS L3VPN hoàn chỉnh.

## Sáu ý cần nắm để giải thích bằng lời của mình

- VLAN chia miền broadcast; ra ngoài subnet cần gateway.
- HSRP cho host một gateway ảo và cơ chế đổi thiết bị Active. Phải đặt ACL ở cả hai thành viên.
- LACP gộp link; nó không tự biến hai switch độc lập thành một switch logic. Trong topology, LACP nằm ở các cặp core.
- OSPF tìm đường trong site. BGP trao đổi và lọc prefix ở biên site/ISP. Prefix phải có trong RIB rồi mới kiểm tra dữ liệu.
- GRE là tunnel logic; IPsec bảo vệ tunnel. Hai chức năng khác nhau.
- Hai spine cho thêm đường đi. Server gắn một leaf vẫn chịu ảnh hưởng nếu leaf đó mất.

## Cách giải thích code demo

`catalog()` mô tả 9 bài bằng dữ liệu. `address()`/`gateway()` lấy IP từ model. `prepare()` dùng API start/stop và chỉ chờ console các node mới bật. Node chung đang nóng không bị giành console Telnet. `card()` chỉ in hướng dẫn. `choose()` đổi số bài. `finally` dừng node thuộc phiên và khôi phục auto-close. File không gọi hàm tự ping hay hàm nạp config. Bản cuối chỉ được kiểm tra cú pháp tĩnh theo yêu cầu tiết kiệm VPN.
