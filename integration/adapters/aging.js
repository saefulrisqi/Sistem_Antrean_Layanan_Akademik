import { formatTimeWib } from "../../utils/format";

export function agingStages(queue) {
  return (queue?.aging_preview || []).map((stage, index, all) => {
    const items = stage.ordered.map(row => ({
      ...row, masuk: formatTimeWib(row.entered),
      tunggu: index ? "+" + stage.minutes + " mnt kerja" :
        (queue.ordered_queue.find(t => t.ticket_number === row.id)?.estimated_wait ?? "-") + " mnt"
    }));
    const prev = all[index - 1]?.ordered || [];
    const trace = items.flatMap(row => {
      const from = prev.find(old => old.id === row.id)?.curr;
      return from && from !== row.curr ? [row.id + " • " + from + " → " + row.curr] : [];
    });
    return {
      label: (index ? "Proyeksi tanpa pelayanan • +" + stage.minutes + " menit kerja" : "Antrean aktif") +
        " • Heap " + stage.heap_priority,
      order: items.map(x => x.id).join(" → "),
      items,
      heap: stage.heap.map(id => items.find(x => x.id === id)),
      trace: index ? trace : queue.aging_events.map(e => e.action + " • #" + e.ticket_id),
      button: index + 1 < all.length ? "Proyeksi +" + all[index + 1].minutes + " menit" : "Muat ulang"
    };
  });
}
