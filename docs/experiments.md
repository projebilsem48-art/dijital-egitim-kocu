# Deney günlüğü (ablation)

Her yeni sinyal eklendiğinde: tarih, sinyal, veri kümesi, nDCG@3 / P@3 (önce → sonra), not.

## 2026-12-14 — Öneri tabanı (ölçülmedi)

- Sinyaller: küratör alakası (1-3), düzey uyumu, yayıncı güveni, dil, OpenAlex atıf yüzdeliği.
- Ağırlıklar elle verildi (`config/ranking.toml`): 0,45 / 0,20 / 0,15 / 0,10 / 0,10.
- **Henüz ablation yok**: altın küme (uzman etiketleri) olmadığı için nDCG@3 / P@3 hesaplanamadı.
  Altın küme gelince önce yalnızca-alaka tabanı ölçülecek, sonra her sinyal tek tek eklenecek.
