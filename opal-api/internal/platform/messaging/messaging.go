package messaging

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"log/slog"
	"sync"
	"time"
)

// Envelope is the canonical async event message contract (ready for NATS JetStream in Phase 2).
type Envelope struct {
	ID            string    `json:"id"`
	Type          string    `json:"type"`
	TenantID      string    `json:"tenantId"`
	CorrelationID string    `json:"correlationId,omitempty"`
	OccurredAt    time.Time `json:"occurredAt"`
	Payload       any       `json:"payload"`
}

// NewEnvelope builds a timestamped Envelope with a unique ID.
func NewEnvelope(eventType, tenantID, correlationID string, payload any) Envelope {
	return Envelope{
		ID:            "msg_" + randomHex(8),
		Type:          eventType,
		TenantID:      tenantID,
		CorrelationID: correlationID,
		OccurredAt:    time.Now().UTC(),
		Payload:       payload,
	}
}

// Publisher sends domain events to an async message broker (e.g., NATS JetStream).
type Publisher interface {
	Publish(ctx context.Context, subject string, env Envelope) error
}

// LogPublisher logs envelopes via slog for local dev when no broker is attached.
type LogPublisher struct {
	logger *slog.Logger
}

func NewLogPublisher(logger *slog.Logger) *LogPublisher {
	if logger == nil {
		logger = slog.Default()
	}
	return &LogPublisher{logger: logger}
}

func (p *LogPublisher) Publish(_ context.Context, subject string, env Envelope) error {
	p.logger.Info("async_event_published",
		"subject", subject,
		"event_id", env.ID,
		"type", env.Type,
		"tenant_id", env.TenantID,
		"correlation_id", env.CorrelationID,
	)
	return nil
}

// MemoryPublisher records published envelopes in memory for unit/integration tests.
type MemoryPublisher struct {
	mu     sync.Mutex
	Events []Envelope
}

func (p *MemoryPublisher) Publish(_ context.Context, _ string, env Envelope) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.Events = append(p.Events, env)
	return nil
}

func randomHex(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}
