package events

import (
	"context"
	"errors"
	"sort"
	"sync"
	"time"
)

var (
	ErrNotFound     = errors.New("event not found")
	ErrAlreadyEnded = errors.New("event already ended")
)

// Store defines tenant-scoped persistence operations for events and stream state.
// Swap MemoryStore for MongoDB (sessions/history) + Postgres (billing/plans) in Phase 2.
type Store interface {
	Ping(ctx context.Context) error
	Create(ctx context.Context, ev Event) (Event, error)
	Get(ctx context.Context, tenantID, id string) (Event, error)
	GetByStreamKey(ctx context.Context, streamKey string) (Event, error)
	List(ctx context.Context, tenantID string) ([]Event, error)
	MarkLive(ctx context.Context, streamKey, connectionID string) (Event, error)
	MarkReconnecting(ctx context.Context, streamKey string) (Event, error)
	End(ctx context.Context, tenantID, id string) (Event, error)
	UpdateStreamState(ctx context.Context, streamKey string, upd StreamStateUpdate) (Event, error)
}

// MemoryStore is a concurrency-safe in-memory Store for local dev and tests.
type MemoryStore struct {
	mu      sync.RWMutex
	byID    map[string]Event
	byKey   map[string]string
	nowFunc func() time.Time
}

// NewMemoryStore creates an initialized MemoryStore.
func NewMemoryStore() *MemoryStore {
	return &MemoryStore{
		byID:    make(map[string]Event),
		byKey:   make(map[string]string),
		nowFunc: time.Now,
	}
}

func (s *MemoryStore) Ping(_ context.Context) error {
	return nil
}

func (s *MemoryStore) Create(_ context.Context, ev Event) (Event, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	now := s.nowFunc().UTC()
	ev.CreatedAt = now
	ev.UpdatedAt = now
	s.byID[ev.ID] = ev
	s.byKey[ev.StreamKey] = ev.ID
	return ev, nil
}

func (s *MemoryStore) Get(_ context.Context, tenantID, id string) (Event, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	ev, ok := s.byID[id]
	if !ok || ev.TenantID != tenantID {
		return Event{}, ErrNotFound
	}
	return ev, nil
}

func (s *MemoryStore) GetByStreamKey(_ context.Context, streamKey string) (Event, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	id, ok := s.byKey[streamKey]
	if !ok {
		return Event{}, ErrNotFound
	}
	ev, ok := s.byID[id]
	if !ok {
		return Event{}, ErrNotFound
	}
	return ev, nil
}

func (s *MemoryStore) List(_ context.Context, tenantID string) ([]Event, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	items := make([]Event, 0, len(s.byID))
	for _, ev := range s.byID {
		if ev.TenantID == tenantID {
			items = append(items, ev)
		}
	}
	sort.Slice(items, func(i, j int) bool {
		return items[i].CreatedAt.After(items[j].CreatedAt)
	})
	return items, nil
}

func (s *MemoryStore) MarkLive(_ context.Context, streamKey, connectionID string) (Event, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	id, ok := s.byKey[streamKey]
	if !ok {
		return Event{}, ErrNotFound
	}
	ev := s.byID[id]
	if ev.Status == StatusEnded {
		return Event{}, ErrAlreadyEnded
	}

	now := s.nowFunc().UTC()
	ev.Epoch++
	ev.ConnectionID = connectionID
	ev.Status = StatusLive
	if ev.StartedAt == nil {
		ev.StartedAt = &now
	}
	ev.UpdatedAt = now
	s.byID[id] = ev
	return ev, nil
}

func (s *MemoryStore) MarkReconnecting(_ context.Context, streamKey string) (Event, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	id, ok := s.byKey[streamKey]
	if !ok {
		return Event{}, ErrNotFound
	}
	ev := s.byID[id]
	if ev.Status == StatusEnded {
		return ev, nil
	}

	ev.Status = StatusReconnecting
	ev.UpdatedAt = s.nowFunc().UTC()
	s.byID[id] = ev
	return ev, nil
}

func (s *MemoryStore) End(_ context.Context, tenantID, id string) (Event, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	ev, ok := s.byID[id]
	if !ok || ev.TenantID != tenantID {
		return Event{}, ErrNotFound
	}
	if ev.Status == StatusEnded {
		return ev, nil
	}

	now := s.nowFunc().UTC()
	ev.Status = StatusEnded
	ev.EndedAt = &now
	ev.UpdatedAt = now
	s.byID[id] = ev
	return ev, nil
}

func (s *MemoryStore) UpdateStreamState(_ context.Context, streamKey string, upd StreamStateUpdate) (Event, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	id, ok := s.byKey[streamKey]
	if !ok {
		return Event{}, ErrNotFound
	}
	ev := s.byID[id]
	if upd.HLSSeq > ev.HLSSeq {
		ev.HLSSeq = upd.HLSSeq
	}
	if upd.LastSegment != "" {
		ev.LastSegment = upd.LastSegment
	}
	ev.UpdatedAt = s.nowFunc().UTC()
	s.byID[id] = ev
	return ev, nil
}
