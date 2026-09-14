import { useEffect, useState, useRef, useCallback } from 'react';
import { ResearchSSEEvent, ResearchEventType } from '@/types/api';
import { API_BASE_URL } from '@/lib/api-client';

export type UserFacingPhase =
  | 'Understanding request'
  | 'Planning research'
  | 'Searching flights'
  | 'Searching hotels'
  | 'Checking weather'
  | 'Checking transport'
  | 'Verifying sources'
  | 'Resolving conflicts'
  | 'Optimizing itinerary'
  | 'Research completed';

export function mapEventToPhase(event?: ResearchSSEEvent): UserFacingPhase {
  if (!event) return 'Understanding request';
  const type = event.event_type;
  const category = (event.payload?.category || event.payload?.task_name || '').toLowerCase();

  if (type === 'research.started') return 'Understanding request';
  if (type === 'research.completed') return 'Research completed';
  if (type === 'research.claim.verified') return 'Verifying sources';
  if (type === 'research.conflict.detected') return 'Resolving conflicts';

  if (category.includes('flight')) return 'Searching flights';
  if (category.includes('hotel') || category.includes('accommodation')) return 'Searching hotels';
  if (category.includes('weather') || category.includes('climate')) return 'Checking weather';
  if (category.includes('transport') || category.includes('transit')) return 'Checking transport';
  if (category.includes('visa') || category.includes('attraction')) return 'Verifying sources';

  if (type === 'research.progress') return 'Optimizing itinerary';
  return 'Planning research';
}

export function useResearchSSE(runId: string | null) {
  const [events, setEvents] = useState<ResearchSSEEvent[]>([]);
  const [currentPhase, setCurrentPhase] = useState<UserFacingPhase>('Understanding request');
  const [isStreaming, setIsStreaming] = useState<boolean>(false);
  const [isCompleted, setIsCompleted] = useState<boolean>(false);
  const [isError, setIsError] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reconnectCount, setReconnectCount] = useState<number>(0);

  const lastEventIdRef = useRef<number>(0);
  const eventSourceRef = useRef<EventSource | null>(null);

  const connect = useCallback(() => {
    if (!runId) return;

    let url = `${API_BASE_URL}/api/research/${runId}/progress`;
    if (lastEventIdRef.current > 0) {
      url += `?last_event_id=${lastEventIdRef.current}`;
    }

    const es = new EventSource(url);
    eventSourceRef.current = es;
    setIsStreaming(true);

    es.onmessage = (e) => {
      try {
        const parsed: ResearchSSEEvent = JSON.parse(e.data);
        if (e.lastEventId) {
          lastEventIdRef.current = parseInt(e.lastEventId, 10);
        } else if (parsed.sequence_id) {
          lastEventIdRef.current = parsed.sequence_id;
        }

        setEvents((prev) => [...prev, parsed]);
        setCurrentPhase(mapEventToPhase(parsed));

        if (parsed.event_type === 'research.completed') {
          setIsCompleted(true);
          setIsStreaming(false);
          es.close();
        }
      } catch (err) {
        console.error('Error parsing SSE event:', err);
      }
    };

    // Generic fallback event listener for event-named SSE streams
    const eventTypes: ResearchEventType[] = [
      'research.started',
      'research.task.started',
      'research.task.completed',
      'research.task.failed',
      'research.claim.extracted',
      'research.claim.verified',
      'research.conflict.detected',
      'research.progress',
      'research.completed',
    ];

    eventTypes.forEach((evtType) => {
      es.addEventListener(evtType, (e: MessageEvent) => {
        try {
          const parsed: ResearchSSEEvent = JSON.parse(e.data);
          if (e.lastEventId) {
            lastEventIdRef.current = parseInt(e.lastEventId, 10);
          } else if (parsed.sequence_id) {
            lastEventIdRef.current = parsed.sequence_id;
          }

          setEvents((prev) => {
            // Deduplicate by sequence_id or timestamp
            if (prev.some((p) => p.sequence_id === parsed.sequence_id && parsed.sequence_id !== undefined)) {
              return prev;
            }
            return [...prev, parsed];
          });
          setCurrentPhase(mapEventToPhase(parsed));

          if (evtType === 'research.completed') {
            setIsCompleted(true);
            setIsStreaming(false);
            es.close();
          }
        } catch (err) {
          console.error(`Error parsing SSE event ${evtType}:`, err);
        }
      });
    });

    es.onerror = (err) => {
      console.warn('SSE connection error, attempting reconnect...', err);
      es.close();
      setIsStreaming(false);

      // Reconnect if not completed
      if (!isCompleted) {
        setReconnectCount((c) => c + 1);
        setTimeout(() => {
          connect();
        }, 2000);
      } else {
        setIsError(true);
        setErrorMessage('Connection closed');
      }
    };
  }, [runId, isCompleted]);

  useEffect(() => {
    if (runId) {
      setEvents([]);
      setIsCompleted(false);
      setIsError(false);
      lastEventIdRef.current = 0;
      connect();
    }

    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
    };
  }, [runId, connect]);

  return {
    events,
    currentPhase,
    isStreaming,
    isCompleted,
    isError,
    errorMessage,
    reconnectCount,
  };
}
