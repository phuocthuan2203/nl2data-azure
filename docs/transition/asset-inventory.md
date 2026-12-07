# Danh mục tài sản nghiên cứu

Cập nhật P3.5.1 ngày 07/12/2026. Trong tài liệu này, `unified/` và `worktrees/` lần lượt chỉ `~/development/nl2sql-unified/` và `~/development/nl2sql-worktrees/`. Đã đối chiếu dữ liệu nguồn theo revision, hash và phép thử phục hồi. Phân tích ngữ nghĩa và đề xuất đồ thị nằm trong [kiểm toán tri thức Financial](financial-knowledge-audit.md).

## Financial PostgreSQL

| Tài sản | Nguồn và revision | Kết quả kiểm chứng |
|---|---|---|
| Dataset gốc | PKDD’99 Financial của Petr Berka và Marta Sochorova. CTU ghi nhận bổ sung FK và tách số định danh khai sinh thành ngày sinh và giới tính. | Codebook là căn cứ cho nghĩa nghiệp vụ. Catalog PostgreSQL quyết định kiểu dữ liệu và khóa vật lý. [Codebook lưu trữ](https://web.archive.org/web/20180506061559/http://lisp.vse.cz/pkdd99/Challenge/berka.htm) · [CTU Financial](https://relational.fel.cvut.cz/dataset/Financial) |
| Bản đóng gói | BIRD Team, Mini-Dev 1024, PostgreSQL Financial; revision `5b256b5a9c17478f06ed6912612e9a14d17065c8`, annotation revision `colleague_review_fixes_20261025` theo `unified/data/financial/dataset/sources/sources.json` tại `90e4bf7177f6450e2984bea8fa3b5cd6c7ede635`. | Đối chiếu README ở đúng revision trong checkout dataset được nêu trong provenance. README công bố CC BY-SA 4.0 và dẫn đến registry PostgreSQL của BIRD. Revision annotation là nhận dạng lịch sử; kiểm chứng snapshot dựa trên image/seed, DDL và nội dung từng bảng. [Dataset card](https://huggingface.co/datasets/birdsql/bird_mini_dev/raw/5b256b5a9c17478f06ed6912612e9a14d17065c8/README.md) |
| Seed SQL | `/opt/dii/seed.sql.gz` trong image BIRD `3036197201/bird-mini-dev-postgresql`, tag `harbor-minidev1024-r1-financial-6d111d08ed18-1e876b3a`. Digest của OCI index và manifest `linux/amd64` nằm trong [manifest snapshot](../../data/financial/dataset/snapshot-manifest.json). | Docker Hub xác nhận digest của index, trùng repo digest cục bộ. Đã trích seed 11.428.860 byte, xác minh gzip và SHA-256 `6d111d08ed187649c550e42e91d7615b5a3f7fa809e5c9ccb18a555f1c8b34c7`. Seed tạo 8 bảng, nạp dữ liệu, rồi tạo PK/FK. [Metadata registry](https://hub.docker.com/v2/repositories/3036197201/bird-mini-dev-postgresql/tags/harbor-minidev1024-r1-financial-6d111d08ed18-1e876b3a/) |
| DDL | `pg_dump` 14.12 từ `nl2sql-financial-db` qua role chỉ đọc và từ bản khôi phục tạm cùng phiên bản. | Hai bản dump chỉ schema trùng byte, SHA-256 `1b9278c69cde837b3b3da3004aba1838c1d6d32f255fa24ca2f518d7b413f806`. [schema.sql](../../data/financial/schema/schema.sql) bỏ một dòng trắng cuối tệp, SHA-256 `d7090630779e33f9a7d1388bf63bb01c1fb57737ade768f91458989f4faf2d7b`. Seed đã bao gồm DDL. |
| Metadata catalog | `unified/data/financial/schema/{physical-schema,schema-snapshot}.json` tại `90e4bf7177f6450e2984bea8fa3b5cd6c7ede635`. | Khôi phục nguyên byte [physical-schema.json](../../data/financial/schema/physical-schema.json) và [schema-snapshot.json](../../data/financial/schema/schema-snapshot.json). Hash của catalog `f7b046dbda485d94c0c957d911a771133f7a1430de203e65f3ef4d1099a10a54` khớp manifest canonical. Hash tệp snapshot `95ed4a48cec47735947255a73c40ae70da5d64c43f30512f00f0f33f6da5bd3d`. Catalog lưu tên, ordinal, kiểu, nullable, default, PK/FK và chỉ mục. |
| Dữ liệu đã phục hồi | PostgreSQL 14.12, UTF8, `en_US.utf8`, schema `public`. Bản đối chứng là `nl2sql-financial-db`, đọc bằng `nl2sql_financial_readonly`. | 1.079.680 dòng, 55 cột, 8 PK, 8 FK, 8 chỉ mục PK, 0 UNIQUE và 0 CHECK do người dùng định nghĩa. SHA-256 trên toàn bộ dòng của từng bảng trùng giữa bản khôi phục và nguồn lịch sử. Dữ liệu và đối tượng nghiệp vụ của hai engines cần cùng pin theo manifest. [Trình kiểm tra snapshot](../../data/financial/dataset/verify-snapshot.py) |

| Bảng | Dòng | Cột | PK | FK đi ra |
|---|---:|---:|---|---|
| `account` | 4.500 | 4 | `account_id` | `district_id → district.district_id` |
| `card` | 892 | 4 | `card_id` | `disp_id → disp.disp_id` |
| `client` | 5.369 | 4 | `client_id` | `district_id → district.district_id` |
| `disp` | 5.369 | 4 | `disp_id` | `account_id → account.account_id`, `client_id → client.client_id` |
| `district` | 77 | 16 | `district_id` | — |
| `loan` | 682 | 7 | `loan_id` | `account_id → account.account_id` |
| `order` | 6.471 | 6 | `order_id` | `account_id → account.account_id` |
| `trans` | 1.056.320 | 10 | `trans_id` | `account_id → account.account_id` |

Fingerprint cấu trúc lịch sử `46233b5be6ec99777d0c2aa2ee888b0a53835f951002c82c83f7a83154a7f2f2` bao gồm metadata môi trường PostgreSQL. Fingerprint dữ liệu lịch sử `3093002e410f1d94fed83f04251ce888e66bed6ed780192827c1dcea832c0240` đếm dòng và thống kê FK. Bản bàn giao P1 còn nêu `515d2a3d647a88057a47f1bb4600aae42a56cb89b8aad24e44204ec33d5f9308`, hiện thiếu artifact và phương pháp để đối chiếu. Phép kiểm P3.5.1 băm từng luồng `COPY TO STDOUT` UTF8 theo thứ tự PK, ISO YMD và `extra_float_digits=3`, bao phủ toàn bộ nội dung dòng theo thứ tự cột của catalog. [Metadata và hash từng bảng](../../data/financial/dataset/snapshot-manifest.json)

### Tái lập snapshot cục bộ đã kiểm chứng

Chạy từ gốc repository trên máy `linux/amd64` có Docker và Python 3. Nếu chưa có image cục bộ, lấy bằng `docker pull --platform linux/amd64 "$financial_image"` sau khi đặt biến bên dưới. Lần kiểm chứng này dùng image đã có trên máy.

```bash
(
  set -euo pipefail
  financial_image=3036197201/bird-mini-dev-postgresql@sha256:55338a993e12a17776921b537997a73b1e54779f419068de5d91d20156308c9c
  financial_tmp=$(mktemp -d /tmp/nl2data-financial.XXXXXX)
  trap 'rm -rf -- "$financial_tmp"' EXIT
  docker run --pull=never --rm --network none --entrypoint /bin/cat \
    "$financial_image" /opt/dii/seed.sql.gz > "$financial_tmp/seed.sql.gz"
  printf '%s  %s\n' 6d111d08ed187649c550e42e91d7615b5a3f7fa809e5c9ccb18a555f1c8b34c7 \
    "$financial_tmp/seed.sql.gz" | sha256sum -c -

  financial_verify="nl2data-verify-financial-$$"
  docker run --pull=never --rm -d --network none --user postgres \
    --name "$financial_verify" --entrypoint /bin/sleep "$financial_image" infinity >/dev/null
  trap 'docker stop "$financial_verify" >/dev/null; rm -rf -- "$financial_tmp"' EXIT
  docker exec "$financial_verify" /usr/lib/postgresql/14/bin/initdb -D /tmp/financial-pg \
    --encoding=UTF8 --locale=en_US.utf8 -A trust >/dev/null
  docker exec "$financial_verify" /usr/lib/postgresql/14/bin/pg_ctl -D /tmp/financial-pg \
    -l /tmp/financial-pg.log -o '-c listen_addresses= -k /tmp' -w start >/dev/null
  docker exec "$financial_verify" createdb -h /tmp -U postgres financial
  docker exec "$financial_verify" pg_dump -h /tmp -U postgres -w -Fc \
    -f /tmp/financial-before-import.dump financial
  gzip -dc "$financial_tmp/seed.sql.gz" | docker exec -i "$financial_verify" \
    psql -h /tmp -U postgres -X -w -q -v ON_ERROR_STOP=1 --single-transaction -d financial
  docker exec "$financial_verify" pg_dump -h /tmp -U postgres -w -d financial \
    --schema=public --schema-only --no-owner --no-privileges --no-comments \
    | sed -e '${/^$/d;}' | cmp data/financial/schema/schema.sql -
  python3 data/financial/dataset/verify-snapshot.py -- docker exec -i "$financial_verify" \
    psql -h /tmp -U postgres -d financial
)
```

Quy trình trích duy nhất seed SQL nghiệp vụ từ image và nhập vào database tạm qua Unix socket. Khi chia sẻ asset do BIRD cấp phép, ghi công, dẫn giấy phép, nêu thay đổi và áp dụng ShareAlike cho bản chuyển thể thuộc phạm vi giấy phép. Quyền phân phối lại codebook PKDD’99 và archive upstream gốc chưa được xác lập riêng. [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

## Tri thức Financial

| Tài sản | Nguồn và revision | Xử lý trong P3.5.1 |
|---|---|---|
| Codebook và nguồn đối chứng | `unified/data/financial/dataset/sources/` tại `90e4bf71`. Bản chép codebook `pkdd99-financial-data-guide.txt` có SHA-256 `ea1e57c95dd491f72314d83a35c7e71fe127bf70d414204bdf5f3b00b0fa39b4`, khớp `sources.json`. Nguồn đối chứng gồm CTU, catalog và các kiểm tra snapshot V01–V05. | Dùng để đối chiếu nghĩa bảng/cột, mã và giới hạn. Chỉ dẫn nguồn codebook và hash. |
| Release `i1-financial-v1` | `unified/data/financial/knowledge/canonical/i1-financial-v1/`, lần đầu được lưu tại `965a744a946c2553e5ece700cbb3ff33662d2990`. Có bản cùng byte trong `worktrees/T3`, `T0-p1-candidate`, `P4-T0`, `P4-CORE16-FINAL`, `P4-G-T1` đến `P4-G-T4` và `P4-R7P`. | Khôi phục nguyên bốn tệp về cùng đường dẫn. [Manifest](../../data/financial/knowledge/canonical/i1-financial-v1/manifest.json) ghi phê duyệt 01/12/2026, BK01–BK06, hash từng JSONL và ràng buộc snapshot. SHA-256 manifest `e8b3a10aa3356d59a2da5f11c333c2e4ad05a8e7b321eed1094ef336a23cf380`. |
| Bằng chứng review | `worktrees/T0/plans/reports/K1-financial-supplemental-evidence.md`, checkout `8fd15cfa9192d980c441e900c0bc966a7a8d3292`, SHA-256 `39c36be7e21690d7e4cbd35d8e37051a5cf39c09c3ec9d3b46f993037e7fd60b`. Manifest trỏ tới báo cáo K1 cuối do chủ sở hữu giữ. | Đã đối chiếu V01–V05 qua báo cáo tổng hợp và tham chiếu canonical. Kiểm tra chỉ đọc cho thấy A4 hợp lệ ở 77/77 dòng (`K001`), đúng 16.666 giao dịch ngoại lệ (`K002`), 4.500/4.500 tài khoản có đúng một OWNER (`K005`), và 0/682 tài khoản có khoản vay có nhiều hơn một khoản (`K088`). Bản báo cáo K1 cuối và bộ receipt gốc chưa được xác minh trực tiếp. |
| Foundation P3 và các bản trung gian | `unified/data/financial/knowledge/{accepted-knowledge.jsonl,semantic-foundation.json,unresolved-knowledge.jsonl}` tại `90e4bf71` ghi 108 tri thức được chấp nhận ở P3. | Tham khảo lịch sử. Bản bàn giao còn nhắc đề xuất 81 đơn vị. Nguồn dùng chung hiện tại là release 79 đơn vị đã xác minh. |

## Đồ thị và truy xuất lịch sử

| Tài sản | Vị trí và revision | Thẩm quyền |
|---|---|---|
| ETF Neo4j v1 và A4 | `unified/data/etf/graph/` tại đường dẫn hiện hành từ `a8def0fb9eebb6d9801119bbb5d318775030e968`. Định nghĩa trong `schema/constraints.cypher`, `representation-contract.md`, `loader/{representation,loader}.py`. `a4-final-acceptance.json` ghi readback A4. | Có thẩm quyền lịch sử cho ETF. `dump/neo4j.dump` là dump cũ. A4 candidate và A3 rollback nằm trong `~/development/nl2sql-reinit-archive/preflight-20261031-01/graph-recovery/A3-A4-recovery.tar`, đã xác nhận archive hiện diện và đối chiếu mô tả tại `unified/docs/recovery/graph-recovery.md`. |
| Financial P4, 45 bản ghi | `unified/data/financial/runtime/proposed/` tại `97377f3a47d97b3273b8556971142d6d067c0be5`. Có `graph-nodes.jsonl`, `graph-edges.jsonl`, `graph-physical-schema.json`, bundle `graph/financial-bundle-v1/` và script `data/financial/scripts/build_p4_artifacts.py`. | Đã kiểm tra số đỉnh/cạnh trong export và hash của sáu tệp trong bundle. SHA-256 manifest `70b713521faa8d36f72f1a709bf7c18db794aeb7a0cdc6bcfe6ec42d08c3dd8a`. Dùng để giải thích lần kế thừa mô hình ETF, trước release canonical. |
| Financial canonical, 79 bản ghi | Builder `unified/data/financial/scripts/build-proposed-canonical.py`, bundle `packages/proposed-core-v2/proposed/knowledge/assets/financial-bundle-v1/` tại `d169f23951be59bf59c465e062ee43aad80f92d9` (`worktrees/T1`). Đối chiếu hai biểu diễn trong `data/financial/runtime/equivalence/canonical-i1-financial-v1.json` tại `a2bd5d9e8b75fcbf1384256543cc2940f1ded2be`. | Đã xác minh hash cả sáu tệp của bundle và mapping từng K-ID. SHA-256 manifest `cacd4369cd5ae99e631dec9f956ff8c25cc5265eb70dd8c3f217ca46534d99e8`. Đây là bằng chứng lịch sử về projection. Bản thiết kế mới dựa trên canonical và catalog. |
| Loader và retrieval | `data/etf/graph/loader/` gồm builder/ingest Neo4j, `src/engines/proposed/retrieval/{neo4j_reader,bundle,retriever}.py` tải bundle, dẫn xuất bằng chứng và tìm đường JOIN, `packages/proposed-core-v2/proposed/knowledge/{financial,graph,retrieval}.py` dựng/dò graph cục bộ. Các worktree P4 có sửa đổi về ràng buộc FK, dependency, và giữ bằng chứng. | Tham khảo hành vi, loại lỗi và giới hạn. [Đối chiếu các thế hệ và kết quả retrieval](financial-knowledge-audit.md#4-các-thế-hệ-đồ-thị-và-bằng-chứng-truy-xuất) |

## Tài sản đã ghi nhận ở P1

| Nhóm | Nguồn đã ghi nhận | Phạm vi sử dụng |
|---|---|---|
| Yêu cầu và kế hoạch cũ | `unified/docs/requirements/{00-srs,proposed}.md`, `unified/MIGRATION-PLAN.md`, các phân tích P3/P4 trong `unified/data/financial/analysis/`. | Bằng chứng lịch sử. Áp dụng [SRS hiện hành](../00-srs.md) và [thiết kế hiện hành](../00-project-design.md). |
| Đánh giá độc lập | Bàn giao P1 dẫn `nl2sql-evaluation` tại tag `p3-complete`, commit `9572c65f1327be9082ce22a309d682dc41991401`, và chỉ định phương pháp, tài liệu domain/schema và manifest chia sẻ làm nguồn tham khảo. | Duy trì quyền quản lý của evaluator với ca, oracle, đáp án, reply và trace. Các số lượng trong P1 (120 formal, 30 development, 120 typed oracle) là thông tin bàn giao. Áp dụng [đặc tả đánh giá hiện hành](../00-evaluation.md) về SSA, FAA và các chỉ số liên quan. |
| Thử nghiệm Azure | `~/development/azure-experiment/`, tài liệu assessment, metadata dependency và demo tích hợp. | Bằng chứng về stack và vấn đề egress PostgreSQL. [Đặc tả công nghệ hiện hành](../00-tech-stack.md) |
| Điều phối phát triển | AgentKit, Git worktree và các cấu hình điều phối lịch sử được ghi nhận ở P1. | Quyền hiện hành được áp dụng theo từng phiên. Tính cô lập khi chạy evaluator cần được xác lập riêng. [Bài học triển khai](implementation-lessons.md) |

## Điểm còn mở

- Registry công khai xác nhận image đã pin. Phép thử import dùng image cục bộ; khả năng kết nối PostgreSQL Azure cần kiểm chứng ở giai đoạn triển khai.
- Giấy phép của codebook/nguồn PKDD’99 gốc cần xác nhận riêng nếu dự án muốn đóng gói hoặc phân phối các tệp đó.
- Bản đầy đủ của báo cáo K1 cuối và receipt gốc vẫn thuộc phạm vi xác nhận của chủ sở hữu. Manifest hiện giữ checksum và định danh cần thiết để đối chiếu sau.
