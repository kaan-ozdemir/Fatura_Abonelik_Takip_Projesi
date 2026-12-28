"""Matplotlib PDF: Türkçe destekli DejaVu Sans ve seçili vade aralığı."""
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from .models import tl


def export_pdf(service, path, start, end):
    summary = service.summary(start, end)
    rows = service.invoices(start=start, end=end)
    with PdfPages(path, metadata={'Title': 'FATURA+ Dönem Raporu', 'Author': 'Kaan Özdemir'}) as pdf:
        fig = Figure(figsize=(11.69, 8.27), layout='constrained')
        fig.suptitle(f'FATURA+ | {start} – {end}', fontfamily='DejaVu Sans')
        axes = fig.subplots(1, 2)
        cats = service.category_report(start=start, end=end)
        if cats:
            axes[0].barh([r['kategori'] for r in cats], [r['toplam'] / 100 for r in cats], color='#4c80e9')
        else:
            axes[0].text(.5, .5, 'Bu dönemde fatura bulunamadı', ha='center', transform=axes[0].transAxes)
        axes[0].set_title('Kategori yükümlülükleri (TL)')
        axes[1].bar(['Ödenen', 'Ödenmeyen'], [summary['odenen'] / 100, summary['kalan'] / 100], color=['#25b997', '#f2a34d'])
        axes[1].set_title(f"Toplam: {tl(summary['toplam'])}")
        pdf.savefig(fig)
        for offset in range(0, max(len(rows), 1), 22):
            fig = Figure(figsize=(11.69, 8.27))
            ax = fig.subplots()
            ax.axis('off')
            ax.set_title(f'Fatura ayrıntıları | {start} – {end}', pad=20)
            values = [[r['baslik'][:45], r['kategori'][:24], r['son_odeme_tarihi'], tl(r['tutar_kurus']), r['durum']]
                      for r in rows[offset:offset + 22]]
            if values:
                table = ax.table(cellText=values, colLabels=['Fatura', 'Kategori', 'Vade', 'Tutar', 'Durum'], loc='upper center',
                                 colWidths=[.32, .23, .16, .16, .13])
                table.auto_set_font_size(False)
                table.set_fontsize(9)
                table.scale(1, 1.65)
            else:
                ax.text(.5, .5, 'Kayıt bulunamadı', ha='center')
            pdf.savefig(fig, bbox_inches='tight')
    return len(rows)
