import { TripWorkspace } from '@/types/api';

/**
 * Generates an iCalendar (.ics) string for the workspace itinerary.
 */
export function generateICSContent(trip: TripWorkspace): string {
  const title = trip.user_query || 'Vazhikaatti AI Travel Itinerary';
  const now = new Date().toISOString().replace(/[-:]/g, '').split('.')[0] + 'Z';

  let eventsStr = '';
  const items = trip.itinerary || [];

  items.forEach((item: any, idx: number) => {
    const dtStart = now;
    const summary = item.title || `Day ${idx + 1} Activity`;
    const description = (item.description || '').replace(/\n/g, ' ');

    eventsStr += `
BEGIN:VEVENT
UID:ws-${trip.workspace_id}-item-${idx}@vazhikaatti.ai
DTSTAMP:${dtStart}
DTSTART:${dtStart}
SUMMARY:${summary}
DESCRIPTION:${description}
END:VEVENT`;
  });

  return `BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Vazhikaatti AI//Travel Itinerary//EN
CALSCALE:GREGORIAN
X-WR-CALNAME:${title}${eventsStr}
END:VCALENDAR`;
}

/**
 * Downloads a file dynamically in the browser.
 */
export function downloadFile(filename: string, content: string, contentType: string) {
  const blob = new Blob([content], { type: contentType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

/**
 * Exports offline travel bundle JSON.
 */
export function exportOfflineBundle(trip: TripWorkspace) {
  const bundle = {
    workspace_id: trip.workspace_id,
    user_query: trip.user_query,
    created_at: trip.created_at,
    updated_at: trip.updated_at,
    itinerary: trip.itinerary,
    notes: trip.notes,
    disruption_alerts: trip.disruption_alerts,
    exported_at: new Date().toISOString(),
    offline_notice: 'This offline bundle contains verified travel claims and itinerary notes.',
  };

  const jsonStr = JSON.stringify(bundle, null, 2);
  downloadFile(`vazhikaatti-trip-${trip.workspace_id}.json`, jsonStr, 'application/json');
}

/**
 * Exports ICS file.
 */
export function exportICSFile(trip: TripWorkspace) {
  const icsStr = generateICSContent(trip);
  downloadFile(`vazhikaatti-trip-${trip.workspace_id}.ics`, icsStr, 'text/calendar;charset=utf-8');
}
