package stack

// Stack is a LIFO stack of ints.
type Stack struct{ items []int }

// Push adds v to the top.
func (s *Stack) Push(v int) { s.items = append(s.items, v) }

// Pop removes and returns the top item; ok is false if the stack is empty.
func (s *Stack) Pop() (v int, ok bool) {
	if len(s.items) == 0 {
		return 0, false
	}
	v = s.items[len(s.items)-1]
	s.items = s.items[:len(s.items)-1]
	return v, true
}
